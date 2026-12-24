import json

import pytest

from fileops import ConversionPipeline, FileOps, combine_files


def test_json_to_xml_and_back(tmp_path):
    source = tmp_path / "data.json"
    xml_path = tmp_path / "data.xml"
    json_path = tmp_path / "roundtrip.json"
    source.write_text(json.dumps({"person": {"name": "Ada", "tags": ["math", "code"]}}),
                      encoding="utf-8")

    FileOps().convert(source, xml_path)
    FileOps().convert(xml_path, json_path)

    assert json.loads(json_path.read_text(encoding="utf-8")) == {
        "root": {"person": {"name": "Ada", "tags": ["math", "code"]}}
    }


def test_html_to_markdown(tmp_path):
    source = tmp_path / "page.html"
    target = tmp_path / "page.md"
    source.write_text("<h1>Title</h1><p>Hello <strong>world</strong>.</p>"
                      '<a href="https://example.com">Link</a>', encoding="utf-8")

    FileOps().convert(source, target)

    text = target.read_text(encoding="utf-8")
    assert "# Title" in text
    assert "**world**" in text
    assert "[Link](https://example.com)" in text


def test_markdown_to_html(tmp_path):
    pytest.importorskip("markdown")
    source = tmp_path / "page.md"
    target = tmp_path / "page.html"
    source.write_text("# Hello\n\nA **bold** word.", encoding="utf-8")

    FileOps().convert(source, target)

    text = target.read_text(encoding="utf-8")
    assert "<h1>Hello</h1>" in text
    assert "<strong>bold</strong>" in text


def test_csv_to_excel_and_json(tmp_path):
    pytest.importorskip("openpyxl")
    source = tmp_path / "records.csv"
    source.write_text("name,score\nAda,10\n", encoding="utf-8")

    xlsx = tmp_path / "records.xlsx"
    json_path = tmp_path / "records.json"
    FileOps().convert(source, xlsx)
    FileOps().convert(source, json_path)

    assert FileOps().load(xlsx).data["Sheet1"][0]["name"] == "Ada"
    assert json.loads(json_path.read_text(encoding="utf-8")) == [{"name": "Ada", "score": "10"}]


def test_excel_to_csv_requires_sheet_for_multi_sheet(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    workbook = openpyxl.Workbook()
    workbook.active.title = "First"
    workbook.active.append(["name"])
    workbook.active.append(["Ada"])
    second = workbook.create_sheet("Second")
    second.append(["name"])
    second.append(["Grace"])
    source = tmp_path / "multi.xlsx"
    workbook.save(source)

    with pytest.raises(ValueError, match="multiple sheets"):
        FileOps().convert(source, tmp_path / "out.csv")


def test_combine_csv_files_to_json(tmp_path):
    first, second = tmp_path / "a.csv", tmp_path / "b.csv"
    first.write_text("name\nAda\n", encoding="utf-8")
    second.write_text("name\nGrace\n", encoding="utf-8")
    output = tmp_path / "combined.json"

    combine_files([first, second], output)

    records = json.loads(output.read_text(encoding="utf-8"))
    assert records == [
        {"source_file": "a.csv", "name": "Ada"},
        {"source_file": "b.csv", "name": "Grace"},
    ]


def test_conversion_pipeline(tmp_path):
    source = tmp_path / "records.json"
    destination = tmp_path / "records.csv"
    source.write_text('[{"name":"Ada","score":10}]', encoding="utf-8")

    ConversionPipeline([".json", ".csv"]).run(source, destination)

    assert destination.read_text(encoding="utf-8").splitlines() == ["name,score", "Ada,10"]


def test_conversion_pipeline_custom_step(tmp_path):
    source = tmp_path / "input.txt"
    destination = tmp_path / "output.txt"
    source.write_text("hello", encoding="utf-8")

    def uppercase(src, dst):
        dst.write_text(src.read_text(encoding="utf-8").upper(), encoding="utf-8")
        return dst

    ConversionPipeline([uppercase]).run(source, destination)

    assert destination.read_text(encoding="utf-8") == "HELLO"


def test_parquet_requires_optional_dependency(tmp_path):
    source = tmp_path / "records.csv"
    source.write_text("name\nAda\n", encoding="utf-8")
    target = tmp_path / "records.parquet"
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        with pytest.raises(ImportError, match="PyArrow"):
            FileOps().convert(source, target)
    else:
        FileOps().convert(source, target)
        assert target.is_file()
