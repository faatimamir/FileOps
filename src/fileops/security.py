"""Defensive checks for untrusted file uploads.

These checks are policy helpers, not a malware sandbox. Always parse untrusted
files in an isolated worker with resource limits.
"""
from __future__ import annotations

import shutil
import stat
import subprocess
import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from fileops.intelligence import detect_file_type, validate_file


def _unsafe_archive_name(name: str) -> bool:
    """Return True for absolute, drive-qualified, or parent-traversal ZIP names."""
    normalized = name.replace("\\", "/")
    posix = PurePosixPath(normalized)
    windows = PureWindowsPath(name)
    return (
        posix.is_absolute()
        or windows.is_absolute()
        or bool(windows.drive)
        or ".." in posix.parts
        or any(part in {"", "."} for part in posix.parts[:-1])
    )


def inspect_upload(
    path: str | Path,
    *,
    max_size_bytes: int = 25 * 1024 * 1024,
    max_archive_members: int = 2_000,
    max_uncompressed_bytes: int = 250 * 1024 * 1024,
    max_archive_entry_bytes: int = 100 * 1024 * 1024,
    max_compression_ratio: float = 100.0,
    reject_symlinks: bool = True,
    reject_mime_mismatch: bool = True,
    allowed_extensions: set[str] | None = None,
    check_integrity: bool = True,
    scan_clamav: bool = False,
    clamav_timeout: int = 30,
) -> dict[str, Any]:
    """Inspect an upload and return a JSON-serializable accept/reject report.

    Args:
        path: A server-controlled temporary path, not a user-supplied destination.
        max_size_bytes: Maximum compressed/on-disk file size.
        max_archive_members: Maximum number of ZIP entries.
        max_uncompressed_bytes: Maximum total declared expanded ZIP size.
        max_archive_entry_bytes: Maximum declared expanded size of one ZIP entry.
        max_compression_ratio: Maximum per-entry expansion ratio.
        reject_symlinks: Reject symbolic links instead of following them.
        reject_mime_mismatch: Reject detected content whose MIME differs from its
            filename-derived MIME type.
        allowed_extensions: Optional allow-list such as {".pdf", ".docx"}.
        check_integrity: Run FileOps format-specific corruption/truncation checks.
        scan_clamav: Run the host's ClamAV clamscan executable when available.

    This does not guarantee safety. MIME/signature checks and active-content
    heuristics cannot identify every malicious file.
    """
    p = Path(path)
    report: dict[str, Any] = {
        "path": str(p),
        "valid": False,
        "problems": [],
        "warnings": [],
        "checks": {},
    }

    try:
        file_stat = p.lstat()
    except OSError as exc:
        report["problems"].append(f"Upload cannot be accessed: {exc}")
        return report

    if reject_symlinks and stat.S_ISLNK(file_stat.st_mode):
        report["problems"].append("Symbolic-link uploads are not accepted.")
        return report
    if not stat.S_ISREG(file_stat.st_mode):
        report["problems"].append("Upload is not a regular file.")
        return report

    size = file_stat.st_size
    report["size_bytes"] = size
    report["checks"]["size_limit"] = size <= max_size_bytes
    if size > max_size_bytes:
        report["problems"].append(f"File exceeds the {max_size_bytes}-byte size limit.")
        # Avoid hashing or parsing a file that already violates the size policy.
        return report

    try:
        detected = detect_file_type(p)
        report["file_type"] = detected
        report["checks"]["extension_match"] = not detected["extension_mismatch"]
        if detected["extension_mismatch"]:
            report["problems"].append(detected["extension_mismatch_reason"])
        if detected["mime_mismatch"]:
            message = "Filename MIME type differs from detected content."
            (report["problems"] if reject_mime_mismatch else report["warnings"]).append(message)
        if allowed_extensions is not None:
            allowed = {ext.lower() if ext.startswith(".") else f".{ext.lower()}"
                       for ext in allowed_extensions}
            accepted = p.suffix.lower() in allowed
            report["checks"]["allowed_extension"] = accepted
            if not accepted:
                report["problems"].append(
                    f"File extension {p.suffix or '(none)'} is not in the allowed list."
                )
    except (OSError, ValueError) as exc:
        report["problems"].append(f"Could not inspect file type: {exc}")
        return report

    if zipfile.is_zipfile(p):
        try:
            with zipfile.ZipFile(p) as archive:
                items = archive.infolist()
                total = sum(item.file_size for item in items)
                ratios = [
                    item.file_size / max(item.compress_size, 1)
                    for item in items if not item.is_dir()
                ]
                max_ratio = max(ratios, default=1.0)
                encrypted = any(item.flag_bits & 1 for item in items)
                unsafe_paths = [
                    item.filename for item in items
                    if _unsafe_archive_name(item.filename)
                ]
                symlink_entries = [
                    item.filename for item in items
                    if stat.S_ISLNK(item.external_attr >> 16)
                ]
                oversized_entries = [
                    item.filename for item in items
                    if item.file_size > max_archive_entry_bytes
                ]
                report["archive"] = {
                    "members": len(items),
                    "uncompressed_bytes": total,
                    "max_compression_ratio": round(max_ratio, 2),
                    "encrypted_members": encrypted,
                    "unsafe_paths": unsafe_paths[:20],
                    "symlink_entries": symlink_entries[:20],
                    "oversized_entries": oversized_entries[:20],
                }
                if len(items) > max_archive_members:
                    report["problems"].append("Archive contains too many entries.")
                if total > max_uncompressed_bytes:
                    report["problems"].append("Archive expands beyond the allowed size.")
                if max_ratio > max_compression_ratio:
                    report["problems"].append("Archive has a suspicious compression ratio.")
                if oversized_entries:
                    report["problems"].append("Archive contains an oversized entry.")
                if encrypted:
                    report["problems"].append(
                        "Encrypted archive entries cannot be inspected and are not accepted."
                    )
                if unsafe_paths:
                    report["problems"].append("Archive contains path traversal filenames.")
                if symlink_entries:
                    report["problems"].append("Archive contains symbolic-link entries.")
                limits_ok = not any(
                    phrase in " ".join(report["problems"]).lower()
                    for phrase in ("archive contains", "archive expands", "archive has")
                )
                report["checks"]["archive_limits"] = limits_ok
                if limits_ok:
                    bad_member = archive.testzip()
                    if bad_member:
                        report["problems"].append(f"Corrupt ZIP member: {bad_member}")
                        report["checks"]["archive_integrity"] = False
                    else:
                        report["checks"]["archive_integrity"] = True
        except (OSError, zipfile.BadZipFile, RuntimeError, EOFError) as exc:
            report["problems"].append(f"Archive integrity check failed: {exc}")
            report["checks"]["archive_integrity"] = False

    if p.suffix.lower() in {".pdf", ".docm", ".xlsm", ".pptm"}:
        with p.open("rb") as stream:
            sample = stream.read(min(size, 8 * 1024 * 1024))
        markers = [
            marker.decode("ascii")
            for marker in (
                b"/JavaScript", b"/JS", b"/OpenAction", b"/EmbeddedFile",
                b"vbaProject.bin",
            )
            if marker in sample
        ]
        if markers:
            report["active_content_markers"] = markers
            report["warnings"].append(
                "Potential active or embedded content requires review."
            )

    if check_integrity:
        try:
            validation = validate_file(p, max_size_bytes=max_size_bytes)
            integrity_problems = [
                problem for problem in validation["problems"]
                if "integrity" in problem.lower()
                or "end-of-file" in problem.lower()
                or "corrupt" in problem.lower()
                or "footer magic" in problem.lower()
                or "empty" in problem.lower()
            ]
            report["checks"]["content_integrity"] = not integrity_problems
            report["problems"].extend(integrity_problems)
        except Exception as exc:
            report["checks"]["content_integrity"] = False
            report["problems"].append(
                f"Content integrity inspection failed: {type(exc).__name__}: {exc}"
            )

    if scan_clamav:
        scanner = shutil.which("clamscan")
        if not scanner:
            report["checks"]["clamav"] = False
            report["problems"].append(
                "ClamAV requested but clamscan is not installed."
            )
        else:
            try:
                scan = subprocess.run(
                    [scanner, "--no-summary", "--", str(p.resolve())],
                    capture_output=True,
                    text=True,
                    timeout=clamav_timeout,
                    check=False,
                )
                report["checks"]["clamav"] = scan.returncode == 0
                report["clamav_output"] = (scan.stdout or scan.stderr).strip()
                if scan.returncode == 1:
                    report["problems"].append("ClamAV reported a detection.")
                elif scan.returncode != 0:
                    report["problems"].append(
                        "ClamAV scan did not complete successfully."
                    )
            except subprocess.TimeoutExpired:
                report["checks"]["clamav"] = False
                report["problems"].append("ClamAV scan timed out.")

    report["valid"] = not report["problems"]
    return report


__all__ = ["inspect_upload"]
