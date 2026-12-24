"""Format conversions, multi-file combination and conversion pipelines."""

import csv
import json
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Iterable


def _optional_import(module: str, extra: str, package: str) -> Any:
    try:
        return __import__(module)
    except ImportError as exc:
        raise ImportError(f"FileOps is missing its required {package} dependency. Reinstall with: pip install --upgrade fileops") from exc


def _records(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list) and all(isinstance(item, dict) for item in data):
        return data
    if isinstance(data, dict) and data and all(
        isinstance(value, list) and all(isinstance(row, dict) for row in value)
        for value in data.values()
    ):
        if len(data) != 1:
            raise ValueError("Select a worksheet with sheet_name before converting to a single table.")
        return next(iter(data.values()))
    if isinstance(data, dict):
        return [{"key": key, "value": value} for key, value in data.items()]
    raise ValueError("This conversion requires tabular records or a JSON object.")


def _xml_to_data(path: Path) -> Any:
    root = ET.parse(path).getroot()

    def node_value(node: ET.Element) -> Any:
        children = list(node)
        if not children:
            return node.text or ""
        result: dict[str, Any] = {}
        for child in children:
            value = node_value(child)
            if child.tag in result:
                if not isinstance(result[child.tag], list):
                    result[child.tag] = [result[child.tag]]
                result[child.tag].append(value)
            else:
                result[child.tag] = value
        return result

    return {root.tag: node_value(root)}


def _data_to_xml(data: Any, root_name: str = "root") -> ET.Element:
    def append(parent: ET.Element, name: str, value: Any) -> None:
        if isinstance(value, dict):
            child = ET.SubElement(parent, str(name))
            for key, nested in value.items():
                append(child, str(key), nested)
        elif isinstance(value, list):
            for item in value:
                append(parent, str(name), item)
        else:
            ET.SubElement(parent, str(name)).text = "" if value is None else str(value)

    root = ET.Element(root_name)
    if isinstance(data, dict):
        for key, value in data.items():
            append(root, str(key), value)
    elif isinstance(data, list):
        for value in data:
            append(root, "item", value)
    else:
        root.text = "" if data is None else str(data)
    return root


class _HTMLToMarkdown(HTMLParser):
    """Dependency-free HTML-to-Markdown conversion for common content tags."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[str] = []
        self.list_depth = 0
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_map = dict(attrs)
        if tag in {"script", "style", "noscript"}:
            self.skip_depth += 1
        if self.skip_depth:
            return
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self.parts.append("\n\n" + "#" * int(tag[1]) + " ")
        elif tag in {"p", "div", "section", "article", "br"}:
            self.parts.append("\n\n")
        elif tag in {"strong", "b"}:
            self.parts.append("**")
        elif tag in {"em", "i"}:
            self.parts.append("*")
        elif tag == "code":
            self.parts.append(chr(96))
        elif tag == "pre":
            self.parts.append("\n\n" + chr(96) * 3 + "\n")
        elif tag == "a":
            self.links.append(attrs_map.get("href") or "")
            self.parts.append("[")
        elif tag == "img":
            self.parts.append(f"![{attrs_map.get('alt') or ''}]({attrs_map.get('src') or ''})")
        elif tag in {"ul", "ol"}:
            self.list_depth += 1
            self.parts.append("\n")
        elif tag == "li":
            self.parts.append("\n" + "  " * max(self.list_depth - 1, 0) + "- ")
        elif tag == "blockquote":
            self.parts.append("\n\n> ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self.skip_depth:
            self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "section", "article", "li"}:
            self.parts.append("\n")
        elif tag in {"strong", "b"}:
            self.parts.append("**")
        elif tag in {"em", "i"}:
            self.parts.append("*")
        elif tag == "code":
            self.parts.append(chr(96))
        elif tag == "pre":
            self.parts.append("\n" + chr(96) * 3 + "\n")
        elif tag == "a":
            href = self.links.pop() if self.links else ""
            self.parts.append(f"]({href})")
        elif tag in {"ul", "ol"}:
            self.list_depth = max(0, self.list_depth - 1)
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.parts.append(data)

    def markdown(self) -> str:
        return "\n".join(line.rstrip() for line in "".join(self.parts).splitlines()).strip() + "\n"


def _office_to_pdf(source: Path, destination: Path) -> Path:
    executable = shutil.which("libreoffice") or shutil.which("soffice")
    if not executable:
        raise RuntimeError("DOCX/PPTX to PDF requires LibreOffice installed and available as "
                           "'libreoffice' or 'soffice' on PATH.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fileops-office-") as temp_dir:
        output_dir = Path(temp_dir)
        completed = subprocess.run(
            [executable, "--headless", "--convert-to", "pdf", "--outdir",
             str(output_dir), str(source)],
            capture_output=True, text=True, timeout=180, check=False,
        )
        generated = output_dir / f"{source.stem}.pdf"
        if completed.returncode != 0 or not generated.is_file():
            detail = (completed.stderr or completed.stdout).strip()
            raise RuntimeError(f"LibreOffice conversion failed: {detail or 'No PDF was produced.'}")
        shutil.copy2(generated, destination)
    return destination


def _write_csv(rows: list[dict[str, Any]], destination: Path, delimiter: str = ",") -> None:
    headers = list(dict.fromkeys(key for row in rows for key in row))
    with destination.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers, delimiter=delimiter)
        if headers:
            writer.writeheader()
            writer.writerows(rows)


def _write_parquet(data: Any, destination: Path) -> None:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as exc:
        raise ImportError("FileOps is missing its required PyArrow dependency. Reinstall with: pip install --upgrade fileops") from exc
    pq.write_table(pa.Table.from_pylist(_records(data)), destination)


def convert_file(source: str | Path, destination: str | Path, *, overwrite: bool = False,
                 sheet_name: str | None = None) -> Path:
    """Convert between supported formats. Excel multi-sheet exports can select sheet_name."""
    from fileops import FileOps
    from fileops.spreadsheets import read_excel, write_excel

    source_path, target_path = Path(source), Path(destination)
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if target_path.exists() and not overwrite:
        raise FileExistsError(f"Destination already exists: {target_path}")
    source_ext, target_ext = source_path.suffix.lower(), target_path.suffix.lower()

    if source_ext in {".docx", ".pptx"} and target_ext == ".pdf":
        return _office_to_pdf(source_path, target_path)

    result = FileOps().load(source_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if source_ext == ".xlsx" and target_ext in {".csv", ".json", ".parquet"}:
        sheets = read_excel(source_path)
        if sheet_name is not None:
            if sheet_name not in sheets:
                raise KeyError(f"Worksheet not found: {sheet_name}")
            payload: Any = sheets[sheet_name]
        elif len(sheets) == 1:
            payload = next(iter(sheets.values()))
        elif target_ext == ".json":
            payload = sheets
        else:
            raise ValueError(f"Workbook has multiple sheets; pass sheet_name to export to {target_ext}.")
        if target_ext == ".json":
            target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        elif target_ext == ".csv":
            _write_csv(payload, target_path)
        else:
            _write_parquet(payload, target_path)
    elif source_ext in {".csv", ".tsv"} and target_ext == ".xlsx":
        write_excel(result.data, target_path)
    elif target_ext == ".json":
        payload = _xml_to_data(source_path) if source_ext == ".xml" else (
            result.data if result.data is not None else {"text": result.text})
        target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    elif target_ext in {".yaml", ".yml"}:
        yaml = _optional_import("yaml", "conversion", "PyYAML")
        payload = _xml_to_data(source_path) if source_ext == ".xml" else (
            result.data if result.data is not None else {"text": result.text})
        target_path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    elif target_ext == ".jsonl":
        rows = result.data if isinstance(result.data, list) else _records(result.data)
        target_path.write_text("".join(json.dumps(row, ensure_ascii=False, default=str) + "\n"
                                       for row in rows), encoding="utf-8")
    elif target_ext in {".csv", ".tsv"}:
        _write_csv(_records(result.data), target_path, "\t" if target_ext == ".tsv" else ",")
    elif target_ext == ".xml":
        root = _data_to_xml(result.data if result.data is not None else {"text": result.text})
        ET.ElementTree(root).write(target_path, encoding="utf-8", xml_declaration=True)
    elif source_ext in {".html", ".htm"} and target_ext == ".md":
        parser = _HTMLToMarkdown()
        parser.feed(source_path.read_text(encoding="utf-8"))
        target_path.write_text(parser.markdown(), encoding="utf-8")
    elif source_ext in {".md", ".markdown"} and target_ext in {".html", ".htm"}:
        markdown = _optional_import("markdown", "conversion", "Python-Markdown")
        rendered = markdown.markdown(source_path.read_text(encoding="utf-8"), extensions=["tables", "fenced_code"])
        target_path.write_text("<!doctype html>\n<html><head><meta charset=\"utf-8\"></head><body>\n"
                               + rendered + "\n</body></html>\n", encoding="utf-8")
    elif target_ext in {".txt", ".md"}:
        target_path.write_text(result.text or json.dumps(result.data, ensure_ascii=False, indent=2, default=str),
                               encoding="utf-8")
    else:
        raise ValueError(f"Conversion from {source_ext} to {target_ext} is not supported.")
    return target_path


def combine_files(inputs: Iterable[str | Path], destination: str | Path, *,
                  overwrite: bool = False) -> Path:
    """Combine files into JSON, JSONL, CSV, TSV, TXT or Markdown, retaining source names."""
    from fileops import FileOps

    paths = [Path(item) for item in inputs]
    if not paths:
        raise ValueError("At least one input file is required.")
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    target = Path(destination)
    if target.exists() and not overwrite:
        raise FileExistsError(f"Destination already exists: {target}")
    extension = target.suffix.lower()
    loaded = [(path, FileOps().load(path)) for path in paths]
    target.parent.mkdir(parents=True, exist_ok=True)

    if extension in {".json", ".jsonl", ".csv", ".tsv"}:
        records: list[dict[str, Any]] = []
        for path, result in loaded:
            if isinstance(result.data, list) and all(isinstance(row, dict) for row in result.data):
                records.extend({"source_file": path.name, **row} for row in result.data)
            elif isinstance(result.data, dict) and result.data and all(
                isinstance(value, list) and all(isinstance(row, dict) for row in value)
                for value in result.data.values()
            ):
                for sheet, rows in result.data.items():
                    records.extend({"source_file": path.name, "sheet_name": sheet, **row} for row in rows)
            else:
                records.append({"source_file": path.name,
                                "data": result.data if result.data is not None else result.text})
        if extension == ".json":
            target.write_text(json.dumps(records, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        elif extension == ".jsonl":
            target.write_text("".join(json.dumps(row, ensure_ascii=False, default=str) + "\n"
                                      for row in records), encoding="utf-8")
        else:
            _write_csv(records, target, "\t" if extension == ".tsv" else ",")
    elif extension in {".txt", ".md"}:
        sections = [f"# {path.name}\n\n{result.text or json.dumps(result.data, ensure_ascii=False, default=str)}"
                    for path, result in loaded]
        target.write_text("\n\n---\n\n".join(sections) + "\n", encoding="utf-8")
    else:
        raise ValueError("Combined output must be .json, .jsonl, .csv, .tsv, .txt or .md.")
    return target


class ConversionPipeline:
    """Chain extension-based conversions and custom (source_path, destination_path) callables."""

    def __init__(self, steps: Iterable[str | Callable[[Path, Path], Any]] = ()) -> None:
        self.steps: list[str | Callable[[Path, Path], Any]] = list(steps)

    def add(self, step: str | Callable[[Path, Path], Any]) -> "ConversionPipeline":
        if not isinstance(step, str) and not callable(step):
            raise TypeError("A pipeline step must be a target extension or callable.")
        self.steps.append(step)
        return self

    def run(self, source: str | Path, destination: str | Path, *,
            overwrite: bool = False) -> Path:
        source_path, target_path = Path(source), Path(destination)
        if not source_path.is_file():
            raise FileNotFoundError(source_path)
        if target_path.exists() and not overwrite:
            raise FileExistsError(f"Destination already exists: {target_path}")
        if not self.steps:
            raise ValueError("The conversion pipeline has no steps.")
        final_step = self.steps[-1]
        if isinstance(final_step, str):
            expected = final_step if final_step.startswith(".") else f".{final_step}"
            if target_path.suffix.lower() != expected.lower():
                raise ValueError(f"Pipeline ends with {expected}, but destination is {target_path.suffix}.")

        with tempfile.TemporaryDirectory(prefix="fileops-pipeline-") as temp:
            current = source_path
            for index, step in enumerate(self.steps):
                final = index == len(self.steps) - 1
                if isinstance(step, str):
                    extension = step if step.startswith(".") else f".{step}"
                    output = target_path if final else Path(temp) / f"step_{index}{extension}"
                    convert_file(current, output, overwrite=final and overwrite)
                else:
                    suffix = target_path.suffix if final else current.suffix
                    output = target_path if final else Path(temp) / f"step_{index}{suffix}"
                    returned = step(current, output)
                    if isinstance(returned, (str, Path)):
                        output = Path(returned)
                    if not output.is_file():
                        raise RuntimeError(f"Custom pipeline step {index + 1} did not produce {output}.")
                current = output
        return target_path
