import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from flashkit import swf


def tag(code, payload=b"", *, long_header=False):
    if long_header or len(payload) >= 63:
        return struct.pack("<HI", code << 6 | 63, len(payload)) + payload
    return struct.pack("<H", code << 6 | len(payload)) + payload


def sprite(children, *, long_header=False):
    return tag(39, struct.pack("<HH", 1, 1) + children + tag(0), long_header=long_header)


def movie(records, *, compressed=False):
    coords = "".join(f"{value & 255:08b}" for value in (-3, 100, -2, 80))
    bits = "01000" + coords + "000"
    frame_header = int(bits, 2).to_bytes(5, "big") + struct.pack("<HH", 0x187F, 1)
    body = frame_header + records + tag(0)
    signature = b"CWS" if compressed else b"FWS"
    return struct.pack("<3sBI", signature, 10, len(body) + 8) + (zlib.compress(body) if compressed else body)


def anchor(path, payload):
    return {"path": path, "payload_sha256": hashlib.sha256(payload).hexdigest()}


def replacement(code, source_path, source_payload, donor_path, donor_payload):
    return {
        "code": code,
        "source": anchor(source_path, source_payload),
        "donor": anchor(donor_path, donor_payload),
    }


def plan(*replacements):
    return {"schema_version": 1, "replacements": list(replacements)}


class SwfTest(unittest.TestCase):
    def test_inventory_reads_signed_rect_compressed_body_and_recursive_indices(self):
        payload = b"synthetic-payload"
        inventory = swf.inspect(movie(sprite(tag(200, payload)), compressed=True))
        self.assertEqual(inventory["signature"], "CWS")
        self.assertEqual(inventory["version"], 10)
        self.assertEqual(inventory["compression"], "zlib")
        self.assertEqual(inventory["frame_rate"], 24 + 127 / 256)
        self.assertEqual(inventory["frame_count"], 1)
        self.assertEqual(inventory["frame_size_twips"], {"x_min": -3, "x_max": 100, "y_min": -2, "y_max": 80})
        self.assertEqual(
            [(item["path"], item["code"]) for item in inventory["tags"]],
            [([0], 39), ([0, 0], 200), ([0, 1], 0), ([1], 0)],
        )
        self.assertEqual(inventory["tags"][1], {"code": 200, "length": len(payload), **anchor([0, 0], payload)})
        self.assertNotIn(payload.decode("ascii"), json.dumps(inventory))

    def test_transplant_preserves_frame_and_unrelated_wire_bytes(self):
        unchanged = tag(201, b"intact", long_header=True)
        source_child = tag(200, b"short")
        donor_bytes = b"d" * 64
        donor_child = tag(200, donor_bytes)
        source_timeline = sprite(source_child + unchanged)
        source_trailer = tag(202, b"before")
        donor_trailer = tag(202, b"after", long_header=True)
        donor = movie(donor_trailer + donor_child, compressed=True)
        replacements = plan(
            replacement(200, [0, 0], b"short", [1], donor_bytes),
            replacement(202, [1], b"before", [0], b"after"),
        )
        for compressed in (False, True):
            with self.subTest(compressed=compressed):
                source = movie(source_timeline + source_trailer, compressed=compressed)
                expected = movie(sprite(donor_child + unchanged) + donor_trailer, compressed=compressed)
                self.assertEqual(swf.transplant(source, donor, replacements), expected)

    def test_sprite_long_header_remains_long_when_payload_shrinks(self):
        big, small = b"x" * 99, b"y"
        source = movie(sprite(tag(200, big)))
        donor = movie(tag(200, small))
        changes = plan(replacement(200, [0, 0], big, [0], small))
        self.assertEqual(swf.transplant(source, donor, changes), movie(sprite(tag(200, small), long_header=True)))

    def test_wrong_anchors_duplicates_and_overlaps_fail_closed(self):
        source = movie(sprite(tag(200, b"before")))
        donor = movie(sprite(tag(200, b"after")))
        edit = replacement(200, [0, 0], b"before", [0, 0], b"after")
        source_sprite_hash = swf.inspect(source)["tags"][0]["payload_sha256"]
        donor_sprite_hash = swf.inspect(donor)["tags"][0]["payload_sha256"]
        parent_edit = {
            "code": 39,
            "source": {"path": [0], "payload_sha256": source_sprite_hash},
            "donor": {"path": [0], "payload_sha256": donor_sprite_hash},
        }
        cases = (
            (plan(replacement(200, [0, 0], b"stale", [0, 0], b"after")), "source payload hash mismatch"),
            (plan(replacement(200, [0, 0], b"before", [0, 0], b"stale")), "donor payload hash mismatch"),
            (plan({**edit, "code": 201}), "source tag code mismatch"),
            (plan(replacement(200, [0, 9], b"before", [0, 0], b"after")), "path does not exist"),
            (plan(edit, edit), "duplicate source tag path"),
            (plan(edit, parent_edit), "overlapping source paths"),
        )
        for invalid, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(swf.SwfError, error):
                swf.transplant(source, donor, invalid)

    def test_rejects_malformed_containers_and_bounds_cws_decode(self):
        plain = movie(tag(200, b"data"))
        compressed = movie(tag(200, b"data"), compressed=True)
        badly_framed = movie(tag(200, b"data")[:-1])
        cases = (
            (plain[:-1], "FWS file size"),
            (badly_framed, "truncated tag header"),
            (movie(tag(0)), "invalid End tag"),
            (movie(tag(39, b"1234")), "missing End tag"),
            (compressed[:-1], "incomplete CWS zlib"),
            (compressed + b"trailing", "unexpected bytes"),
            (compressed[:4] + struct.pack("<I", 10) + compressed[8:], "decoded size"),
            (b"ZWS" + compressed[3:], "LZMA-compressed SWF"),
        )
        for data, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(swf.SwfError, error):
                swf.inspect(data)

    def test_cli_create_only_outputs_and_absent_output_on_failed_validation(self):
        parser = argparse.ArgumentParser()
        swf.add_cli(parser.add_subparsers(required=True))

        def run(*argv):
            args = parser.parse_args([str(value) for value in argv])
            return args.handler(args)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, donor, instructions, output = (root / name for name in ("source.swf", "donor.swf", "plan.json", "output.swf"))
            inventory_path = root / "inventory.json"
            source_data = movie(tag(200, b"before"))
            donor_data = movie(tag(200, b"after"))
            source.write_bytes(source_data)
            donor.write_bytes(donor_data)
            instructions.write_text(json.dumps(plan(replacement(200, [0], b"before", [0], b"after"))))
            with redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(run("inspect", source), 0)
            self.assertEqual(json.loads(stdout.getvalue()), swf.inspect(source_data))
            self.assertEqual(run("inspect", source, "-o", inventory_path), 0)
            self.assertEqual(json.loads(inventory_path.read_text()), swf.inspect(source_data))
            self.assertEqual(run("transplant", source, donor, instructions, output), 0)
            self.assertEqual(output.read_bytes(), donor_data)

            output_alias = root / "alias.swf"
            output_alias.symlink_to(source)
            for existing in (source, donor, instructions, output, output_alias):
                with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    run("transplant", source, donor, instructions, existing)
            self.assertEqual(source.read_bytes(), source_data)
            self.assertEqual(donor.read_bytes(), donor_data)
            self.assertEqual(output.read_bytes(), donor_data)
            self.assertTrue(output_alias.is_symlink())

            missing = root / "missing.swf"
            instructions.write_text('{"schema_version": 1, "schema_version": 1, "replacements": []}')
            with redirect_stderr(io.StringIO()) as stderr, self.assertRaises(SystemExit):
                run("transplant", source, donor, instructions, missing)
            self.assertIn("duplicate JSON key", stderr.getvalue())
            self.assertFalse(missing.exists())
            self.assertEqual(list(root.glob(".flashkit-*")), [])
