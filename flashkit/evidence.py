"""Evidence utilities for captured frames and externally demuxable audio."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def parse_mask(value):
    try:
        box = tuple(int(part) for part in value.split(","))
        if len(box) != 4 or min(box[:2]) < 0 or min(box[2:]) < 1:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError("mask must be x,y,width,height with positive dimensions")
    return box


def parse_delta(value):
    try:
        number = int(value)
        if not 0 <= number <= 255:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError("delta must be an integer from 0 to 255")
    return number


def compare_frames(before, after, masks=(), max_delta=0):
    try:
        from PIL import Image, ImageChops
    except ImportError as error:
        raise ValueError("compare-frames requires Pillow; install the images extra") from error

    with Image.open(before) as left, Image.open(after) as right:
        if left.size != right.size:
            raise ValueError(f"image dimensions differ: {left.size} and {right.size}")
        width, height = left.size
        if any(getattr(im, "is_animated", False) for im in (left, right)):
            raise ValueError("use still images, not animated containers")
        if any("A" in im.getbands() or "transparency" in im.info for im in (left, right)):
            raise ValueError("composite transparent captures onto the same background first")
        diff = ImageChops.difference(left.convert("RGB"), right.convert("RGB"))
    included = Image.new("L", (width, height), 255)
    for x, y, w, h in masks:
        if x + w > width or y + h > height:
            raise ValueError(f"mask {(x, y, w, h)} exceeds the image bounds")
        included.paste(0, (x, y, x + w, y + h))
    if included.getbbox() is None:
        raise ValueError("masks exclude every pixel")
    red, green, blue = diff.split()
    peak = ImageChops.lighter(red, ImageChops.lighter(green, blue))
    histogram = peak.histogram(mask=included)
    return {
        "size": [width, height],
        "masks_xywh": list(masks),
        "pixels_compared": sum(histogram),
        "pixels_changed": sum(histogram[1:]),
        "pixels_over_threshold": sum(histogram[max_delta + 1:]),
        "max_channel_delta": max(i for i, count in enumerate(histogram) if count),
        "threshold": max_delta,
    }


def run_local(executable, arguments, timeout):
    try:
        return subprocess.run([executable, *arguments], check=True, timeout=timeout,
                              capture_output=True, text=True).stdout
    except FileNotFoundError as error:
        raise ValueError(f"required executable not found: {executable}") from error
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"{executable} timed out after {timeout} seconds") from error
    except subprocess.CalledProcessError as error:
        raise ValueError(f"{executable} exited with status {error.returncode}") from error


def source_digest(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audio_signature(path, timeout, ffmpeg, ffprobe):
    source = path.resolve(strict=True)
    before = source.stat()
    streams = json.loads(run_local(ffprobe, [
        "-v", "error", "-protocol_whitelist", "file", "-select_streams", "a",
        "-show_entries", "stream=sample_rate,channels,channel_layout", "-of", "json", str(source),
    ], timeout)).get("streams", [])
    if len(streams) != 1:
        raise ValueError(f"expected one audio stream, found {len(streams)}")
    metadata = streams[0]
    if not metadata.get("channels") or not metadata.get("sample_rate"):
        raise ValueError("audio sample rate or channel count is unavailable")
    signature = run_local(ffmpeg, [
        "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
        "-threads", "1", "-i", str(source), "-map", "0:a:0", "-c:a", "pcm_f32le",
        "-f", "hash", "-hash", "sha256", "-",
    ], timeout).strip()
    match = re.fullmatch(r"SHA256=([0-9a-f]{64})", signature)
    if not match:
        raise ValueError("FFmpeg did not return a SHA-256 audio hash")
    sha256 = source_digest(source)
    after = source.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
        after.st_size, after.st_mtime_ns, after.st_ctime_ns
    ):
        raise ValueError("input changed during analysis")
    return {
        "source": str(path), "source_sha256": sha256, "pcm_f32le_sha256": match[1],
        "sample_rate": int(metadata["sample_rate"]), "channels": metadata["channels"],
        "channel_layout": "mono" if metadata["channels"] == 1 else metadata.get("channel_layout"),
    }


def audio_index(inputs, timeout, ffmpeg="ffmpeg", ffprobe="ffprobe"):
    groups = {}
    blockers = []
    for path in inputs:
        try:
            row = audio_signature(path, timeout, ffmpeg, ffprobe)
        except (ValueError, OSError) as error:
            blockers.append({"source": str(path), "reason": str(error)})
            continue
        key = tuple(row[k] for k in ("pcm_f32le_sha256", "sample_rate", "channels", "channel_layout"))
        groups.setdefault(key, []).append(row)
    return {"groups": list(groups.values()), "blockers": blockers}


def frame_command(args):
    result = compare_frames(args.before, args.after, args.mask, args.max_delta)
    print(json.dumps(result, indent=2))
    return int(result["pixels_over_threshold"] > 0)


def audio_command(args):
    if args.timeout < 1:
        raise ValueError("timeout must be positive")
    result = audio_index(args.inputs, args.timeout, args.ffmpeg, args.ffprobe)
    print(json.dumps(result, indent=2))
    return 1 if result["blockers"] else 0


def add_cli(commands):
    frames = commands.add_parser("compare-frames", help="compare two still frames outside explicit masks")
    frames.add_argument("before", type=Path)
    frames.add_argument("after", type=Path)
    frames.add_argument("--mask", type=parse_mask, action="append", default=[], metavar="X,Y,W,H")
    frames.add_argument("--max-delta", type=parse_delta, default=0)
    frames.set_defaults(handler=frame_command)
    audio = commands.add_parser("audio-index", help="group local files by full decoded audio")
    audio.add_argument("inputs", nargs="+", type=Path)
    audio.add_argument("--timeout", type=int, default=90, metavar="SECONDS", help="timeout per decoder process")
    audio.add_argument("--ffmpeg", default="ffmpeg", help="path to local FFmpeg")
    audio.add_argument("--ffprobe", default="ffprobe", help="path to local FFprobe")
    audio.set_defaults(handler=audio_command)
