"""Command-line interface for FileOps."""

import argparse
import json
import sys

from fileops import FileOps


def main() -> None:
    parser = argparse.ArgumentParser(prog="fileops", description="Inspect and extract files.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    inspect_parser = subparsers.add_parser("inspect", help="Show basic file information.")
    inspect_parser.add_argument("path")
    extract_parser = subparsers.add_parser("extract", help="Extract file contents.")
    extract_parser.add_argument("path")
    extract_parser.add_argument("--output", "-o")
    args = parser.parse_args()
    ops = FileOps()
    try:
        if args.command == "inspect":
            info = ops.inspect(args.path)
            print(json.dumps({"filename": info.filename, "format": info.format,
                              "mime_type": info.mime_type, "size": info.size}, indent=2))
            return
        result = ops.load(args.path)
        output = json.dumps(result.to_dict(), ensure_ascii=False, indent=2, default=str)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as stream:
                stream.write(output)
        else:
            print(output)
    except Exception as exc:
        print(f"fileops: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
