"""Command-line interface for FileOps."""

import argparse
import json
import sys
from pathlib import Path

from fileops import FileOps


def main() -> None:
    parser = argparse.ArgumentParser(prog="fileops", description="Inspect and process files.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inspect_parser = subparsers.add_parser("inspect", help="Show basic file information.")
    inspect_parser.add_argument("path")

    extract_parser = subparsers.add_parser("extract", help="Extract file contents.")
    extract_parser.add_argument("path")
    extract_parser.add_argument("--output", "-o")

    batch_parser = subparsers.add_parser("batch", help="Process files in a directory.")
    batch_parser.add_argument("path")
    batch_parser.add_argument("--recursive", action="store_true")
    batch_parser.add_argument("--pattern", default="*")

    convert_parser = subparsers.add_parser("convert", help="Convert a supported file.")
    convert_parser.add_argument("source")
    convert_parser.add_argument("destination")
    convert_parser.add_argument("--overwrite", action="store_true")
    convert_parser.add_argument("--sheet", help="Worksheet name for Excel-to-CSV/Parquet conversion.")

    combine_parser = subparsers.add_parser("combine", help="Combine multiple files into one output.")
    combine_parser.add_argument("inputs", nargs="+")
    combine_parser.add_argument("--output", "-o", required=True)
    combine_parser.add_argument("--overwrite", action="store_true")

    audit_parser = subparsers.add_parser("audit", help="Validate uploads and write a JSON processing report.")
    audit_parser.add_argument("paths", nargs="+")
    audit_parser.add_argument("--output", "-o", default="fileops-report.json")
    audit_parser.add_argument("--max-size", type=int, help="Maximum file size in bytes.")

    args = parser.parse_args()
    ops = FileOps()
    try:
        if args.command == "inspect":
            info = ops.inspect(args.path)
            print(json.dumps({"filename": info.filename, "format": info.format,
                              "mime_type": info.mime_type, "size": info.size}, indent=2))
            return
        if args.command == "batch":
            batch = ops.load_many([args.path], recursive=args.recursive, pattern=args.pattern)
            print(json.dumps({
                "succeeded": batch.succeeded,
                "failed": batch.failed,
                "results": [item.to_dict() for item in batch.results],
                "errors": [{"path": str(item.path), "type": item.error_type,
                            "message": item.message} for item in batch.errors],
            }, ensure_ascii=False, indent=2, default=str))
            return
        if args.command == "convert":
            output = ops.convert(args.source, args.destination, overwrite=args.overwrite,
                                 sheet_name=args.sheet)
            print(output)
            return
        if args.command == "combine":
            from fileops import combine_files
            output = combine_files(args.inputs, args.output, overwrite=args.overwrite)
            print(output)
            return
        if args.command == "audit":
            import json
            from fileops import processing_report
            report = processing_report(args.paths, max_size_bytes=args.max_size)
            output = Path(args.output)
            output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            print(output)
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
