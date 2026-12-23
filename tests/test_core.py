import json

import pytest

from fileops import FileOps


def test_inspect_text_file(tmp_path):
    path = tmp_path / "hello.txt"
    path.write_text("hello FileOps", encoding="utf-8")
    info = FileOps().inspect(path)
    assert info.format == "txt"
    assert info.filename == "hello.txt"
    assert info.size == len("hello FileOps")


def test_load_text_file(tmp_path):
    path = tmp_path / "hello.txt"
    path.write_text("hello FileOps", encoding="utf-8")
    result = FileOps().load(path)
    assert result.text == "hello FileOps"
    assert result.format == "txt"


def test_load_json_file(tmp_path):
    path = tmp_path / "data.json"
    path.write_text(json.dumps({"answer": 42}), encoding="utf-8")
    result = FileOps().load(path)
    assert result.data == {"answer": 42}
    assert '"answer": 42' in result.text


def test_load_csv_file(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text("name,score\nAda,10\n", encoding="utf-8")
    result = FileOps().load(path)
    assert result.data == [{"name": "Ada", "score": "10"}]
    assert result.tables[0][0]["name"] == "Ada"


def test_unsupported_extension(tmp_path):
    path = tmp_path / "unknown.bin"
    path.write_bytes(b"data")
    with pytest.raises(ValueError, match="Unsupported file extension"):
        FileOps().inspect(path)


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        FileOps().inspect(tmp_path / "missing.txt")
