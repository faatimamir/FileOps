import stat
import zipfile

from fileops import inspect_upload


def test_upload_rejects_truncated_pdf(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.7\nmissing eof marker")
    report = inspect_upload(path)
    assert report["valid"] is False
    assert report["checks"]["content_integrity"] is False


def test_upload_rejects_windows_drive_traversal_in_zip(tmp_path):
    path = tmp_path / "payload.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(r"C:\\Windows\\startup.bat", "run")
    report = inspect_upload(path)
    assert report["valid"] is False
    assert any("path traversal" in item for item in report["problems"])


def test_upload_rejects_oversized_archive_entry(tmp_path):
    path = tmp_path / "payload.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("large.txt", "x" * 2048)
    report = inspect_upload(path, max_archive_entry_bytes=1024)
    assert report["valid"] is False
    assert any("oversized entry" in item for item in report["problems"])


def test_upload_rejects_symlink(tmp_path):
    target = tmp_path / "actual.txt"
    target.write_text("safe", encoding="utf-8")
    link = tmp_path / "linked.txt"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        return
    report = inspect_upload(link)
    assert report["valid"] is False
    assert any("symbolic-link" in item.lower() for item in report["problems"])
