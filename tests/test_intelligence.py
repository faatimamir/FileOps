import json

import pytest

from fileops import (
    compare_files, detect_encoding, detect_file_type, extract_metadata,
    find_duplicates, processing_report, validate_file,
)


def test_detects_pdf_signature_even_when_extension_is_txt(tmp_path):
    path = tmp_path / "invoice.txt"
    path.write_bytes(b"%PDF-1.7\nbody\n%%EOF")

    result = detect_file_type(path)

    assert result["detected_format"] == "pdf"
    assert result["extension_mismatch"] is True


def test_validates_truncated_pdf(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.7\nsome incomplete data")

    result = validate_file(path)

    assert result["valid"] is False
    assert any("end-of-file marker" in problem for problem in result["problems"])


def test_rejects_invalid_json_content(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text('{"incomplete": ', encoding="utf-8")

    result = validate_file(path)

    assert result["valid"] is False
    assert any("integrity" in problem.lower() or "mismatch" in problem.lower()
               for problem in result["problems"])


def test_hashes_and_groups_duplicate_files(tmp_path):
    first, second, third = tmp_path / "a.txt", tmp_path / "b.txt", tmp_path / "c.txt"
    first.write_text("same", encoding="utf-8")
    second.write_text("same", encoding="utf-8")
    third.write_text("different", encoding="utf-8")

    result = find_duplicates([first, second, third])

    assert result["files_checked"] == 3
    assert result["duplicate_files"] == 2
    assert result["duplicate_groups"][0]["count"] == 2


def test_detects_utf8_bom_encoding(tmp_path):
    path = tmp_path / "bom.txt"
    path.write_bytes(b"\xef\xbb\xbfhello")

    assert detect_encoding(path)["encoding"] == "utf-8-sig"


def test_extracts_file_metadata_and_hash(tmp_path):
    path = tmp_path / "data.txt"
    path.write_text("hello", encoding="utf-8")

    metadata = extract_metadata(path)

    assert metadata["size_bytes"] == 5
    assert len(metadata["sha256"]) == 64
    assert metadata["encoding"]["encoding"] == "utf-8"


def test_json_schema_validation(tmp_path):
    pytest.importorskip("jsonschema")
    path = tmp_path / "user.json"
    path.write_text(json.dumps({"name": "Ada"}), encoding="utf-8")
    schema = {
        "type": "object",
        "required": ["name", "email"],
        "properties": {"name": {"type": "string"}, "email": {"type": "string"}},
    }

    result = validate_file(path, json_schema=schema)

    assert result["valid"] is False
    assert any("JSON Schema validation failed" in problem for problem in result["problems"])


def test_custom_validation_rule(tmp_path):
    path = tmp_path / "data.txt"
    path.write_text("hello", encoding="utf-8")

    result = validate_file(path, rules=[lambda _path, _info: "blocked by policy"])

    assert result["valid"] is False
    assert "blocked by policy" in result["problems"]


def test_compare_files_returns_text_diff(tmp_path):
    first, second = tmp_path / "old.txt", tmp_path / "new.txt"
    first.write_text("line one\nold line\n", encoding="utf-8")
    second.write_text("line one\nnew line\n", encoding="utf-8")

    result = compare_files(first, second)

    assert result["identical"] is False
    assert any("-old line" in line for line in result["text_diff"])
    assert any("+new line" in line for line in result["text_diff"])


def test_processing_report_summarizes_files_and_duplicates(tmp_path):
    first, second, invalid = tmp_path / "one.txt", tmp_path / "copy.txt", tmp_path / "bad.pdf"
    first.write_text("same", encoding="utf-8")
    second.write_text("same", encoding="utf-8")
    invalid.write_bytes(b"%PDF-1.7\ntruncated")

    report = processing_report([first, second, invalid])

    assert report["files_checked"] == 3
    assert report["valid_files"] == 2
    assert report["rejected_files"] == 1
    assert len(report["duplicate_groups"]) == 1
