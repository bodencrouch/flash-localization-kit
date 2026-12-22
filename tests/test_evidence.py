from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave

from flashkit.evidence import audio_index, compare_frames

try:
    from PIL import Image
except ImportError:
    Image = None


@unittest.skipIf(Image is None, "Pillow unavailable")
class FrameEvidence(unittest.TestCase):
    def test_masks_and_thresholds(self):
        with tempfile.TemporaryDirectory() as directory:
            before, after = (Path(directory) / file for file in ("before.png", "after.png"))
            frame = Image.new("RGB", (3, 2))
            frame.save(before)
            frame.putpixel((0, 0), (255, 0, 0))
            frame.putpixel((2, 1), (0, 3, 0))
            frame.save(after)
            result = compare_frames(before, after, [(0, 0, 1, 1)], 2)
            self.assertEqual(result["pixels_compared"], 5)
            self.assertEqual(result["pixels_over_threshold"], 1)
            self.assertEqual(result["max_channel_delta"], 3)
            with self.assertRaisesRegex(ValueError, "every pixel"):
                compare_frames(before, after, [(0, 0, 3, 2)])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable")
class AudioEvidence(unittest.TestCase):
    def test_same_decoded_stream_in_distinct_containers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            wav, flac = path / "tone.wav", path / "tone.flac"
            with wave.open(str(wav), "wb") as stream:
                stream.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
                stream.writeframes(b"\x01\x00\xff\xff" * 4000)
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), str(flac)], check=True)
            result = audio_index([wav, flac, path / "missing.wav"], 15)
            self.assertEqual([len(group) for group in result["groups"]], [2])
            self.assertNotEqual(*(r["source_sha256"] for r in result["groups"][0]))
            self.assertEqual(len(result["blockers"]), 1)


if __name__ == "__main__":
    unittest.main()
