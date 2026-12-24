import json

import pytest

from fileops import FileOps, clean_rows, compare_rows, filter_rows, group_rows, join_rows, profile_rows


def test_batch_load_collects_success_and_errors(tmp_path):
    (tmp_path / "good.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "bad.bin").write_bytes(b"nope")

    result = FileOps().load_many([tmp_path])

    assert result.succeeded == 1
    assert result.failed == 1
    assert result.results[0].text == "hello"
    assert result.errors[0].path.name == "bad.bin"


def test_batch_recursive_and_pattern(tmp_path):
    nested = tmp_path / "nested"
    nested.mkdir()
    (tmp_path / "top.txt").write_text("top", encoding="utf-8")
    (nested / "inner.txt").write_text("inner", encoding="utf-8")
    (nested / "skip.json").write_text("{}", encoding="utf-8")

    result = FileOps().load_many([tmp_path], recursive=True, pattern="*.txt")

    assert [item.filename for item in result.results] == ["top.txt", "inner.txt"]


def test_validate_file(tmp_path):
    path = tmp_path / "valid.json"
    path.write_text('{"ok": true}', encoding="utf-8")

    report = FileOps().validate(path)

    assert report["valid"] is True
    assert report["checks"]["parses"] is True


def test_convert_json_to_csv(tmp_path):
    source = tmp_path / "records.json"
    destination = tmp_path / "records.csv"
    source.write_text(json.dumps([{"name": "Ada", "score": 10}]), encoding="utf-8")

    FileOps().convert(source, destination)

    assert destination.read_text(encoding="utf-8").splitlines() == [
        "name,score",
        "Ada,10",
    ]


def test_convert_xml_to_json(tmp_path):
    source = tmp_path / "source.xml"
    destination = tmp_path / "result.json"
    source.write_text("<person><name>Ada</name><age>36</age></person>", encoding="utf-8")

    FileOps().convert(source, destination)

    assert json.loads(destination.read_text(encoding="utf-8")) == {
        "person": {"name": "Ada", "age": "36"}
    }


def test_convert_refuses_to_overwrite(tmp_path):
    source = tmp_path / "source.json"
    destination = tmp_path / "result.txt"
    source.write_text('{"x": 1}', encoding="utf-8")
    destination.write_text("keep", encoding="utf-8")

    with pytest.raises(FileExistsError):
        FileOps().convert(source, destination)


def test_clean_rows():
    rows = [
        {"name": " Ada ", "value": 1},
        {"name": "Ada", "value": 1},
        {"name": "", "value": None},
    ]

    assert clean_rows(rows, deduplicate=True) == [{"name": "Ada", "value": 1}]


def test_filter_rows():
    rows = [{"score": 4}, {"score": 9}]
    assert filter_rows(rows, lambda row: row["score"] >= 5) == [{"score": 9}]


def test_compare_rows():
    before = [{"id": 1, "value": "old"}, {"id": 2, "value": "same"}]
    after = [{"id": 1, "value": "new"}, {"id": 3, "value": "added"}]

    diff = compare_rows(before, after, key="id")

    assert diff["added"] == [{"id": 3, "value": "added"}]
    assert diff["removed"] == [{"id": 2, "value": "same"}]
    assert diff["changed"][0]["key"] == 1


def test_compare_rows_rejects_duplicate_keys():
    with pytest.raises(ValueError, match="Duplicate key"):
        compare_rows([{"id": 1}, {"id": 1}], [], key="id")

def test_join_rows():
    result = join_rows([{"id": 1, "name": "Ada"}], [{"id": 1, "score": 9}], on="id")
    assert result == [{"id": 1, "name": "Ada", "score": 9}]

def test_group_rows_and_profile():
    rows = [{"team": "A", "score": 2}, {"team": "A", "score": 4}, {"team": "B", "score": 5}]
    grouped = group_rows(rows, by="team", aggregations={"score": "mean", "team": "count"})
    assert grouped[0]["score_mean"] == 3
    profile = profile_rows(rows)
    assert profile["row_count"] == 3
    assert profile["profile"]["score"]["numeric"]["max"] == 5
