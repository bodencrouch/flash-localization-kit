"""Locate Japanese writing candidates in locally exported text and scripts."""
import codecs
import json
from pathlib import Path
import re

KANA = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\uff66-\uff9f]")
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")
MAX_EXPORT_BYTES = 8 * 1024 * 1024


def scan_file(path, encoding):
    with path.open("rb") as stream:
        raw = stream.read(MAX_EXPORT_BYTES + 1)
    if len(raw) > MAX_EXPORT_BYTES:
        raise ValueError("text export exceeds 8 MiB")
    text = raw.decode(encoding)
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        kana = bool(KANA.search(line))
        if kana or HAN.search(line):
            hits.append({"line": number, "signal": "kana" if kana else "han-only"})
    return {"source": str(path), "hits": hits}


def scan_command(args):
    codecs.lookup(args.encoding)
    files, blockers = [], []
    for path in args.inputs:
        try:
            files.append(scan_file(path, args.encoding))
        except (OSError, ValueError) as error:
            # Exception text from codecs may contain bytes from the export.
            reason = "decode error" if isinstance(error, UnicodeError) else str(error)
            blockers.append({"source": str(path), "reason": reason})
    print(json.dumps({"encoding": args.encoding, "files": files, "blockers": blockers}, indent=2))
    return int(bool(blockers))


def add_cli(commands):
    scan = commands.add_parser("scan-text", help="locate kana and Han candidates in exported text files")
    scan.add_argument("inputs", nargs="+", type=Path)
    scan.add_argument("--encoding", default="utf-8-sig", help="Python text encoding, such as cp932 or utf-16")
    scan.set_defaults(handler=scan_command)
