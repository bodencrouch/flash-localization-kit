"""Inspect SWF tag framing and transplant explicitly identified tag records."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import zlib


_MAX_SWF_BYTES = 128 * 1024 * 1024
_MAX_INPUT_BYTES = _MAX_SWF_BYTES + 1024 * 1024
_MAX_PLAN_BYTES = 8 * 1024 * 1024
_MAX_DEPTH = 64
_MAX_TAGS = 200_000
_END = 0
_DEFINE_SPRITE = 39
_TagPath = tuple[int, ...]


class SwfError(ValueError):
    """The container or the replacement plan failed validation."""


@dataclass(frozen=True, slots=True)
class _Tag:
    code: int
    start: int
    payload_start: int
    end: int

    @property
    def length(self) -> int:
        return self.end - self.payload_start


@dataclass(frozen=True, slots=True)
class _Movie:
    signature: bytes
    version: int
    body: bytes
    frame_size: dict[str, int]
    frame_rate: float
    frame_count: int
    tags: dict[_TagPath, _Tag]

    def payload_hash(self, tag: _Tag) -> str:
        return hashlib.sha256(memoryview(self.body)[tag.payload_start:tag.end]).hexdigest()


def _read_bounded(path: Path, limit: int) -> bytes:
    if not path.is_file():
        raise SwfError(f"input is not a regular file: {path}")
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if len(data) > limit:
        raise SwfError(f"input exceeds the {limit}-byte limit: {path}")
    return data


def _decode(data: bytes) -> tuple[bytes, int, bytes]:
    if len(data) < 8:
        raise SwfError("truncated SWF header")
    signature, version, declared_length = struct.unpack_from("<3sBI", data)
    if signature == b"ZWS":
        raise SwfError("ZWS (LZMA-compressed SWF) is unsupported")
    if signature not in (b"FWS", b"CWS"):
        raise SwfError("expected an FWS or CWS signature")
    if not 8 <= declared_length <= _MAX_SWF_BYTES:
        raise SwfError("declared SWF length is outside the supported range")
    expected = declared_length - 8
    if signature == b"FWS":
        if len(data) != declared_length:
            raise SwfError("FWS file size does not match its declared length")
        return signature, version, data[8:]

    decoder = zlib.decompressobj()
    try:
        body = decoder.decompress(memoryview(data)[8:], expected + 1)
    except zlib.error as error:
        raise SwfError(f"invalid CWS zlib stream: {error}") from error
    if len(body) != expected:
        raise SwfError("CWS decoded size does not match its declared length")
    if not decoder.eof:
        raise SwfError("incomplete CWS zlib stream")
    if decoder.unused_data or decoder.unconsumed_tail:
        raise SwfError("unexpected bytes after the CWS zlib stream")
    return signature, version, body


def _frame_header(body: bytes) -> tuple[dict[str, int], int, int, int]:
    if not body:
        raise SwfError("missing SWF frame header")
    bits = body[0] >> 3
    rect_length = (5 + 4 * bits + 7) // 8
    if len(body) < rect_length + 4:
        raise SwfError("truncated SWF frame header")

    rect = int.from_bytes(body[:rect_length], "big")
    offset = rect_length * 8 - 5
    mask = (1 << bits) - 1
    frame_size = {}
    for name in ("x_min", "x_max", "y_min", "y_max"):
        offset -= bits
        raw = (rect >> offset) & mask
        if bits and raw & (1 << (bits - 1)):
            raw -= 1 << bits
        frame_size[name] = raw

    frame_rate, frame_count = struct.unpack_from("<HH", body, rect_length)
    return frame_size, frame_rate, frame_count, rect_length + 4


def _parse(data: bytes) -> _Movie:
    signature, version, body = _decode(data)
    frame_size, frame_rate, frame_count, tag_start = _frame_header(body)
    tags: dict[_TagPath, _Tag] = {}

    def parse_tags(start: int, stop: int, parent: _TagPath) -> None:
        if len(parent) >= _MAX_DEPTH:
            raise SwfError("SWF tag nesting exceeds the depth limit")
        index = 0
        while start < stop:
            path = (*parent, index)
            if len(tags) >= _MAX_TAGS:
                raise SwfError("SWF inventory exceeds the tag count limit")
            if stop - start < 2:
                raise SwfError(f"truncated tag header at {path}")
            header, = struct.unpack_from("<H", body, start)
            code = header >> 6
            length = header & 63
            payload_start = start + 2
            if length == 63:
                if stop - start < 6:
                    raise SwfError(f"truncated long tag header at {path}")
                length, = struct.unpack_from("<I", body, payload_start)
                payload_start += 4

            end = payload_start + length
            if end > stop:
                raise SwfError(f"tag payload extends beyond its parent at {path}")
            tags[path] = _Tag(code, start, payload_start, end)
            if code == _END:
                if length != 0 or end != stop:
                    raise SwfError(f"invalid End tag at {path}")
                return
            if code == _DEFINE_SPRITE:
                if length < 4:
                    raise SwfError(f"truncated DefineSprite header at {path}")
                parse_tags(payload_start + 4, end, path)
            start = end
            index += 1
        raise SwfError(f"missing End tag in timeline {parent}")

    parse_tags(tag_start, len(body), ())
    return _Movie(signature, version, body, frame_size, frame_rate / 256, frame_count, tags)


def inspect(data: bytes) -> dict:
    """Return a JSON-compatible inventory using zero-based tag index paths."""
    movie = _parse(data)
    return {
        "schema_version": 1,
        "signature": movie.signature.decode("ascii"),
        "compression": "zlib" if movie.signature == b"CWS" else "none",
        "version": movie.version,
        "declared_length": len(movie.body) + 8,
        "frame_size_twips": movie.frame_size,
        "frame_rate": movie.frame_rate,
        "frame_count": movie.frame_count,
        "tags": [
            {
                "path": list(path),
                "code": tag.code,
                "length": tag.length,
                "payload_sha256": movie.payload_hash(tag),
            }
            for path, tag in movie.tags.items()
        ],
    }


def _check_anchor(movie: _Movie, anchor: object, code: int, label: str) -> tuple[_TagPath, _Tag]:
    if not isinstance(anchor, dict) or anchor.keys() != {"path", "payload_sha256"}:
        raise SwfError(f"{label} must have path and payload_sha256 fields")
    indices = anchor["path"]
    if (
        not isinstance(indices, list)
        or not 1 <= len(indices) <= _MAX_DEPTH
        or any(type(index) is not int or index < 0 for index in indices)
    ):
        raise SwfError(f"{label} path must be a nonempty list of nonnegative integer indices")
    digest = anchor["payload_sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise SwfError(f"{label} payload_sha256 must be 64 lowercase hexadecimal characters")
    path = tuple(indices)
    tag = movie.tags.get(path)
    if tag is None:
        raise SwfError(f"{label} tag path does not exist: {path}")
    if tag.code != code:
        raise SwfError(f"{label} tag code mismatch at {path}: expected {code}, found {tag.code}")
    if movie.payload_hash(tag) != digest:
        raise SwfError(f"{label} payload hash mismatch at {path}")
    return path, tag


def _tag_header(code: int, length: int, use_long: bool) -> bytes:
    if use_long or length >= 63:
        return struct.pack("<HI", (code << 6) | 63, length)
    return struct.pack("<H", (code << 6) | length)


def transplant(source_data: bytes, donor_data: bytes, plan: object) -> bytes:
    """Copy complete donor tags onto exact source anchors and rebuild enclosing lengths."""
    if (
        not isinstance(plan, dict)
        or plan.keys() != {"schema_version", "replacements"}
        or type(plan["schema_version"]) is not int
        or plan["schema_version"] != 1
    ):
        raise SwfError("expected a schema_version 1 transplant plan")
    records = plan["replacements"]
    if not isinstance(records, list) or not 1 <= len(records) <= _MAX_TAGS:
        raise SwfError("replacements must be a nonempty list within the tag count limit")

    source, donor = _parse(source_data), _parse(donor_data)
    replacements: dict[_TagPath, _Tag] = {}
    ancestors: set[_TagPath] = set()
    for number, record in enumerate(records, 1):
        label = f"replacement {number}"
        if not isinstance(record, dict) or record.keys() != {"code", "source", "donor"}:
            raise SwfError(f"{label} must have code, source and donor fields")
        code = record["code"]
        if type(code) is not int or not 0 <= code <= 1023:
            raise SwfError(f"{label} code must be an integer from 0 to 1023")
        path, _ = _check_anchor(source, record["source"], code, f"{label} source")
        _, donor_tag = _check_anchor(donor, record["donor"], code, f"{label} donor")
        if path in replacements:
            raise SwfError(f"duplicate source tag path: {path}")
        replacements[path] = donor_tag
        ancestors.update(path[:depth] for depth in range(1, len(path)))

    if replacements.keys() & ancestors:
        raise SwfError("overlapping source paths select both a sprite and a descendant")

    donor_view = memoryview(donor.body)
    edits = []
    size_changes: dict[_TagPath, int] = {}
    for path, donor_tag in replacements.items():
        tag = source.tags[path]
        replacement = donor_view[donor_tag.start:donor_tag.end]
        edits.append((tag.start, tag.end, replacement))
        parent = path[:-1]
        size_changes[parent] = size_changes.get(parent, 0) + len(replacement) - (tag.end - tag.start)

    for path in sorted(ancestors, key=len, reverse=True):
        delta = size_changes.get(path, 0)
        if delta == 0:
            continue
        tag = source.tags[path]
        header_size = tag.payload_start - tag.start
        length = tag.length + delta
        if length > _MAX_SWF_BYTES:
            raise SwfError("replacement would exceed the SWF size limit")
        header = _tag_header(tag.code, length, use_long=header_size == 6)
        edits.append((tag.start, tag.payload_start, header))
        parent = path[:-1]
        size_changes[parent] = size_changes.get(parent, 0) + delta + len(header) - header_size

    declared_length = 8 + len(source.body) + size_changes.get((), 0)
    if declared_length > _MAX_SWF_BYTES:
        raise SwfError("replacement would exceed the SWF size limit")
    chunks = []
    source_view = memoryview(source.body)
    cursor = 0
    for start, end, replacement in sorted(edits):
        chunks.extend((source_view[cursor:start], replacement))
        cursor = end
    chunks.append(source_view[cursor:])
    body = b"".join(chunks)
    if source.signature == b"CWS":
        body = zlib.compress(body)
    output = struct.pack("<3sBI", source.signature, source.version, declared_length) + body
    _parse(output)
    return output


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise SwfError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _create_output(path: Path, content: bytes) -> None:
    # Link the completed temporary file into place without a check-then-replace race.
    fd, temporary = tempfile.mkstemp(prefix=".flashkit-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
        os.link(temporary, path)
    finally:
        os.unlink(temporary)


def _run_inspect(args: argparse.Namespace) -> None:
    inventory = inspect(_read_bounded(args.input, _MAX_INPUT_BYTES))
    result = json.dumps(inventory, indent=2) + "\n"
    if args.output is None:
        print(result, end="")
    else:
        _create_output(args.output, result.encode("utf-8"))


def _run_transplant(args: argparse.Namespace) -> None:
    plan_data = _read_bounded(args.plan, _MAX_PLAN_BYTES)
    plan = json.loads(plan_data, object_pairs_hook=_unique_object)
    output = transplant(
        _read_bounded(args.source, _MAX_INPUT_BYTES),
        _read_bounded(args.donor, _MAX_INPUT_BYTES),
        plan,
    )
    _create_output(args.output, output)


def _command(operation, args: argparse.Namespace) -> int:
    try:
        operation(args)
    except (ValueError, OSError, RecursionError) as error:
        args.parser.exit(1, f"{args.parser.prog}: {error}\n")
    return 0


def add_cli(subparsers) -> None:
    """Register inspect and transplant with the application's argument parser."""
    inspect_parser = subparsers.add_parser("inspect", help="inventory SWF tag metadata and payload hashes")
    inspect_parser.add_argument("input", type=Path)
    inspect_parser.add_argument("-o", "--output", type=Path, help="create this JSON file instead of using stdout")
    inspect_parser.set_defaults(parser=inspect_parser, handler=lambda args: _command(_run_inspect, args))

    transplant_parser = subparsers.add_parser("transplant", help="copy hash-anchored tag records into a new SWF")
    transplant_parser.add_argument("source", type=Path)
    transplant_parser.add_argument("donor", type=Path)
    transplant_parser.add_argument("plan", type=Path)
    transplant_parser.add_argument("output", type=Path)
    transplant_parser.set_defaults(parser=transplant_parser, handler=lambda args: _command(_run_transplant, args))
