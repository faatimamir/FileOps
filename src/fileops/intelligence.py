"""File intelligence: signatures, integrity, hashes, metadata and validation."""

from __future__ import annotations

import codecs
import difflib
import hashlib
import json
import mimetypes
import os
import re
import stat
import zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable
from xml.etree import ElementTree


_SIGNATURES: tuple[tuple[bytes, str, str], ...] = (
    (b"%PDF-", "pdf", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"\xff\xd8\xff", "jpg", "image/jpeg"),
    (b"GIF87a", "gif", "image/gif"),
    (b"GIF89a", "gif", "image/gif"),
    (b"PAR1", "parquet", "application/vnd.apache.parquet"),
    (b"SQLite format 3\x00", "sqlite", "application/vnd.sqlite3"),
    (b"\x1f\x8b", "gz", "application/gzip"),
    (b"Rar!\x1a\x07", "rar", "application/vnd.rar"),
    (b"7z\xbc\xaf\x27\x1c", "7z", "application/x-7z-compressed"),
    (b"\x7fELF", "elf", "application/x-elf"),
    (b"MZ", "exe", "application/vnd.microsoft.portable-executable"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "ole", "application/x-ole-storage"),
)

_EXTENSION_FORMATS = {
    ".pdf": "pdf", ".png": "png", ".jpg": "jpg", ".jpeg": "jpg",
    ".gif": "gif", ".parquet": "parquet", ".db": "sqlite", ".sqlite": "sqlite",
    ".gz": "gz", ".rar": "rar", ".7z": "7z", ".zip": "zip", ".exe": "exe",
    ".doc": "ole", ".xls": "ole", ".ppt": "ole",
    ".docx": "docx", ".xlsx": "xlsx", ".pptx": "pptx",
    ".json": "json", ".jsonl": "jsonl", ".xml": "xml",
    ".html": "html", ".htm": "html", ".csv": "csv", ".tsv": "tsv",
    ".txt": "txt", ".md": "md", ".yaml": "yaml", ".yml": "yaml",
}
_FORMAT_MIMES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "ole": "application/x-ole-storage",
    "jsonl": "application/x-ndjson",
    "md": "text/markdown",
    "parquet": "application/vnd.apache.parquet",
    "sqlite": "application/vnd.sqlite3",
    "exe": "application/vnd.microsoft.portable-executable",
}
_TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".json", ".jsonl", ".csv", ".tsv",
                    ".xml", ".html", ".htm", ".yaml", ".yml"}


def _sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def detect_encoding(path: str | Path, sample_size: int = 128 * 1024) -> dict[str, Any]:
    """Detect common Unicode encodings; report low-confidence legacy fallback explicitly."""
    file_path = Path(path)
    with file_path.open("rb") as stream:
        raw = stream.read(sample_size)
    if raw.startswith(codecs.BOM_UTF8):
        return {"encoding": "utf-8-sig", "confidence": "high", "bom": True}
    if raw.startswith(codecs.BOM_UTF16_LE):
        return {"encoding": "utf-16", "confidence": "high", "bom": True}
    if raw.startswith(codecs.BOM_UTF16_BE):
        return {"encoding": "utf-16", "confidence": "high", "bom": True}
    if raw.startswith(codecs.BOM_UTF32_LE) or raw.startswith(codecs.BOM_UTF32_BE):
        return {"encoding": "utf-32", "confidence": "high", "bom": True}
    try:
        raw.decode("utf-8")
        return {"encoding": "utf-8", "confidence": "high", "bom": False}
    except UnicodeDecodeError:
        pass
    for encoding in ("utf-16-le", "utf-16-be"):
        try:
            decoded = raw.decode(encoding)
            if decoded and decoded.count("\x00") > len(decoded) // 4:
                return {"encoding": encoding, "confidence": "medium", "bom": False}
        except UnicodeDecodeError:
            continue
    try:
        raw.decode("cp1252")
        return {"encoding": "cp1252", "confidence": "low", "bom": False,
                "note": "Legacy single-byte encoding guess; confirm when exact encoding matters."}
    except UnicodeDecodeError:
        return {"encoding": None, "confidence": "none", "bom": False}


def _zip_office_type(path: Path) -> tuple[str, str] | None:
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "[Content_Types].xml" not in names:
                return None
            if any(name.startswith("word/") for name in names):
                return "docx", _FORMAT_MIMES["docx"]
            if any(name.startswith("xl/") for name in names):
                return "xlsx", _FORMAT_MIMES["xlsx"]
            if any(name.startswith("ppt/") for name in names):
                return "pptx", _FORMAT_MIMES["pptx"]
            return "zip", "application/zip"
    except (zipfile.BadZipFile, OSError, EOFError):
        return None


def detect_file_type(path: str | Path) -> dict[str, Any]:
    """Identify a file using signatures first, then conservative text-content heuristics."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(file_path)
    extension = file_path.suffix.lower()
    with file_path.open("rb") as stream:
        head = stream.read(8192)

    actual: str | None = None
    mime: str | None = None
    method = "signature"
    office = _zip_office_type(file_path) if head.startswith(b"PK\x03\x04") else None
    if office:
        actual, mime = office
    elif head.startswith(b"PK\x03\x04"):
        actual, mime = "zip", "application/zip"
    else:
        for signature, fmt, signature_mime in _SIGNATURES:
            if head.startswith(signature):
                actual, mime = fmt, signature_mime
                break

    if actual is None:
        method = "content"
        try:
            sample = head.decode("utf-8-sig").lstrip()
        except UnicodeDecodeError:
            sample = ""
        lowered = sample[:2048].lower()
        if sample.startswith(("{", "[")):
            try:
                json.loads(file_path.read_text(encoding="utf-8-sig"))
                actual, mime = "json", "application/json"
            except (ValueError, UnicodeDecodeError):
                pass
        if actual is None and (lowered.startswith("<?xml") or re.match(r"<[a-zA-Z_:]", sample)):
            try:
                ElementTree.parse(file_path)
                actual, mime = "xml", "application/xml"
            except (ElementTree.ParseError, OSError):
                if lowered.startswith(("<!doctype html", "<html")):
                    actual, mime = "html", "text/html"
        if actual is None and lowered.startswith(("<!doctype html", "<html")):
            actual, mime = "html", "text/html"
        if actual is None:
            actual = "text" if sample or not head else "binary"
            mime = "text/plain" if actual == "text" else "application/octet-stream"

    expected = _EXTENSION_FORMATS.get(extension)
    plain_text_formats = {".txt", ".md", ".markdown", ".csv", ".tsv", ".yaml", ".yml", ".jsonl"}
    mismatch = bool(expected and actual != expected and not (actual == "text" and extension in plain_text_formats))
    if expected is None and extension:
        mismatch = True
    guessed_mime, _ = mimetypes.guess_type(file_path.name)
    mime_mismatch = bool(actual != "text" and guessed_mime and mime and guessed_mime != mime)
    return {
        "path": str(file_path),
        "extension": extension,
        "expected_format": expected,
        "detected_format": actual,
        "mime_type": mime,
        "extension_mismatch": mismatch,
        "extension_mismatch_reason": (
            f"Extension suggests {expected or 'an unknown format'}, but content looks like {actual}."
            if mismatch else None
        ),
        "mime_mismatch": mime_mismatch,
        "guessed_mime_type": guessed_mime,
        "detection_method": method,
    }


def extract_metadata(path: str | Path, *, include_hash: bool = True) -> dict[str, Any]:
    """Extract filesystem metadata and content-derived identifiers."""
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(file_path)
    info = file_path.stat()
    result: dict[str, Any] = {
        "filename": file_path.name,
        "suffix": file_path.suffix.lower(),
        "size_bytes": info.st_size,
        "created_or_changed_at": datetime.fromtimestamp(info.st_ctime, timezone.utc).isoformat(),
        "modified_at": datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
        "accessed_at": datetime.fromtimestamp(info.st_atime, timezone.utc).isoformat(),
        "permissions": stat.filemode(info.st_mode),
        "is_symlink": file_path.is_symlink(),
    }
    if include_hash:
        result["sha256"] = _sha256(file_path)
    if file_path.suffix.lower() in _TEXT_EXTENSIONS:
        result["encoding"] = detect_encoding(file_path)
    return result


def _integrity_checks(path: Path, detected: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    size = path.stat().st_size
    if size == 0:
        problems.append("File is empty.")
        return problems
    fmt = detected["detected_format"]
    try:
        if fmt == "pdf":
            with path.open("rb") as stream:
                start = stream.read(1024)
                stream.seek(max(0, size - 4096))
                end = stream.read()
            if b"%PDF-" not in start:
                problems.append("PDF header is missing or not near the beginning.")
            if b"%%EOF" not in end:
                problems.append("PDF end-of-file marker is missing; file may be truncated.")
        elif fmt in {"docx", "xlsx", "pptx", "zip"}:
            with zipfile.ZipFile(path) as archive:
                bad_member = archive.testzip()
                if bad_member:
                    problems.append(f"Corrupt ZIP member: {bad_member}")
                if fmt in {"docx", "xlsx", "pptx"} and "[Content_Types].xml" not in archive.namelist():
                    problems.append("Office Open XML content types are missing.")
        elif fmt == "json" or path.suffix.lower() == ".json":
            json.loads(path.read_text(encoding="utf-8-sig"))
        elif path.suffix.lower() == ".jsonl":
            for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
                if line.strip():
                    try:
                        json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise ValueError(f"Invalid JSONL record on line {line_number}: {exc.msg}") from exc
        elif fmt == "xml" or path.suffix.lower() == ".xml":
            ElementTree.parse(path)
        elif fmt == "gz":
            import gzip
            with gzip.open(path, "rb") as stream:
                while stream.read(1024 * 1024):
                    pass
        elif fmt == "parquet":
            with path.open("rb") as stream:
                stream.seek(-4, os.SEEK_END)
                if stream.read(4) != b"PAR1":
                    problems.append("Parquet footer magic is missing; file may be incomplete.")
    except (OSError, EOFError, ValueError, UnicodeError, zipfile.BadZipFile,
            ElementTree.ParseError, json.JSONDecodeError) as exc:
        problems.append(f"Content integrity check failed: {exc}")
    return problems


def validate_file(
    path: str | Path,
    *,
    json_schema: dict[str, Any] | None = None,
    rules: Iterable[Callable[[Path, dict[str, Any]], bool | str | None]] = (),
    max_size_bytes: int | None = None,
) -> dict[str, Any]:
    """Validate signature/extension, integrity, optional JSON Schema and custom rules.

    Custom rules receive (path, inspection_report); return False or a message to reject.
    """
    file_path = Path(path)
    detected = detect_file_type(file_path)
    problems = _integrity_checks(file_path, detected)
    if detected["extension_mismatch"]:
        problems.append(detected["extension_mismatch_reason"])
    if detected["mime_mismatch"]:
        problems.append("Declared extension MIME type does not match the detected content MIME type.")
    if max_size_bytes is not None and file_path.stat().st_size > max_size_bytes:
        problems.append(f"File exceeds maximum allowed size of {max_size_bytes} bytes.")

    if json_schema is not None:
        if detected["detected_format"] != "json":
            problems.append("JSON Schema was supplied, but the file is not valid JSON content.")
        else:
            try:
                payload = json.loads(file_path.read_text(encoding="utf-8-sig"))
                try:
                    from jsonschema import FormatChecker, validate as schema_validate
                    from jsonschema.exceptions import ValidationError
                except ImportError as exc:
                    raise ImportError("JSON Schema validation requires: pip install 'fileops[schema]'") from exc
                try:
                    schema_validate(instance=payload, schema=json_schema, format_checker=FormatChecker())
                except ValidationError as exc:
                    problems.append(f"JSON Schema validation failed: {exc.message}")
            except (ValueError, UnicodeError) as exc:
                problems.append(f"JSON parsing failed: {exc}")

    inspection = {"detection": detected, "size_bytes": file_path.stat().st_size}
    for index, rule in enumerate(rules, start=1):
        try:
            outcome = rule(file_path, inspection)
            if outcome is False:
                problems.append(f"Custom validation rule {index} rejected the file.")
            elif isinstance(outcome, str) and outcome:
                problems.append(outcome)
        except Exception as exc:
            problems.append(f"Custom validation rule {index} raised {type(exc).__name__}: {exc}")

    return {
        "path": str(file_path),
        "valid": not problems,
        "problems": problems,
        "detection": detected,
        "metadata": extract_metadata(
            file_path,
            include_hash=(max_size_bytes is None or file_path.stat().st_size <= max_size_bytes),
        ),
        "integrity_checks": "passed" if not any("integrity" in p.lower() or "missing" in p.lower()
                                                 or "corrupt" in p.lower() for p in problems) else "failed",
    }


def find_duplicates(paths: Iterable[str | Path]) -> dict[str, Any]:
    """Group files with identical SHA-256 hashes."""
    groups: dict[str, list[str]] = defaultdict(list)
    checked = 0
    for item in paths:
        path = Path(item)
        if path.is_file():
            groups[_sha256(path)].append(str(path))
            checked += 1
    duplicates = [{"sha256": digest, "paths": names, "count": len(names)}
                  for digest, names in groups.items() if len(names) > 1]
    return {"files_checked": checked, "duplicate_groups": duplicates,
            "duplicate_files": sum(group["count"] for group in duplicates)}


def compare_files(first: str | Path, second: str | Path, *, max_text_bytes: int = 2_000_000) -> dict[str, Any]:
    """Compare file hashes and, for small UTF-8 text files, return a unified diff."""
    left, right = Path(first), Path(second)
    if not left.is_file() or not right.is_file():
        raise FileNotFoundError(left if not left.is_file() else right)
    left_hash, right_hash = _sha256(left), _sha256(right)
    report: dict[str, Any] = {
        "first": str(left), "second": str(right),
        "identical": left_hash == right_hash,
        "first_sha256": left_hash, "second_sha256": right_hash,
        "first_size": left.stat().st_size, "second_size": right.stat().st_size,
        "size_difference": right.stat().st_size - left.stat().st_size,
    }
    if max(left.stat().st_size, right.stat().st_size) <= max_text_bytes:
        try:
            a = left.read_text(encoding="utf-8-sig").splitlines()
            b = right.read_text(encoding="utf-8-sig").splitlines()
            report["text_diff"] = list(difflib.unified_diff(
                a, b, fromfile=left.name, tofile=right.name, lineterm=""
            ))
        except UnicodeDecodeError:
            report["text_diff"] = None
    else:
        report["text_diff"] = None
        report["diff_note"] = "Text diff skipped because at least one file exceeds max_text_bytes."
    return report


def processing_report(paths: Iterable[str | Path], *, max_size_bytes: int | None = None) -> dict[str, Any]:
    """Create a JSON-serializable validation summary for a group of uploaded files."""
    reports = []
    for item in paths:
        path = Path(item)
        try:
            reports.append(validate_file(path, max_size_bytes=max_size_bytes))
        except Exception as exc:
            reports.append({"path": str(path), "valid": False,
                            "problems": [f"Inspection failed: {type(exc).__name__}: {exc}"]})
    duplicate_info = find_duplicates(
        report["path"] for report in reports if report.get("metadata", {}).get("sha256")
    )
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "files_checked": len(reports),
        "valid_files": sum(bool(item.get("valid")) for item in reports),
        "rejected_files": sum(not bool(item.get("valid")) for item in reports),
        "duplicate_groups": duplicate_info["duplicate_groups"],
        "files": reports,
    }


__all__ = [
    "compare_files", "detect_encoding", "detect_file_type", "extract_metadata",
    "find_duplicates", "processing_report", "validate_file",
]
