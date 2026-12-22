import argparse
import sys

from . import evidence, swf, text


def main():
    parser = argparse.ArgumentParser(prog="flashkit", description="Local Flash localization tools")
    commands = parser.add_subparsers(required=True, dest="command")
    swf.add_cli(commands)
    evidence.add_cli(commands)
    text.add_cli(commands)
    args = parser.parse_args()
    try:
        return args.handler(args)
    except (ValueError, OSError, LookupError) as error:
        print(f"flashkit: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
