"""Main FileOps interface."""

import csv
import json
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from fileops.core.detector import detect_format, detect_mime_type
from fileops.core.models import FileInfo, FileResult


class _TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        value = data.strip()
        if value:
            self.parts.append(value)


class FileOps:
    """Unified entry point for file inspection and extraction."""

    def inspect(self, path: str | Path) -> FileInfo:
        """Inspect a file without parsing its contents."""
        file_path = Path(path)
        if not file_path.is_file():
            raise FileNotFoundError(f"File does not exist: {file_path}")
        return FileInfo(path=file_path, filename=file_path.name,
                        extension=file_path.suffix.lower(), format=detect_format(file_path),
                        mime_type=detect_mime_type(file_path), size=file_path.stat().st_size)

    def load(self, path: str | Path, *, encoding: str = "utf-8") -> FileResult:
        """Load a supported file into a normalized result."""
        info = self.inspect(path)
        file_path, fmt = info.path, info.format

        if fmt in {"txt", "markdown"}:
            return self._result(info, text=file_path.read_text(encoding=encoding))
        if fmt == "json":
            data = json.loads(file_path.read_text(encoding=encoding))
            return self._result(info, text=json.dumps(data, ensure_ascii=False, indent=2), data=data)
        if fmt in {"csv", "tsv"}:
            delimiter = "\t" if fmt == "tsv" else ","
            with file_path.open("r", encoding=encoding, newline="") as stream:
                rows = list(csv.DictReader(stream, delimiter=delimiter))
            return self._result(info, data=rows, tables=[rows])
        if fmt == "jsonl":
            records = [json.loads(line) for line in file_path.read_text(encoding=encoding).splitlines()
                       if line.strip()]
            return self._result(info, data=records,
                                text="\n".join(json.dumps(item, ensure_ascii=False) for item in records))
        if fmt == "html":
            parser = _TextHTMLParser()
            parser.feed(file_path.read_text(encoding=encoding))
            return self._result(info, text="\n".join(parser.parts))
        if fmt == "xml":
            root = ET.parse(file_path).getroot()
            text = "\n".join(value.strip() for value in root.itertext() if value.strip())
            return self._result(info, text=text, metadata={"root_tag": root.tag})
        if fmt == "yaml":
            yaml = self._optional_import("yaml", "yaml", "PyYAML")
            data = yaml.safe_load(file_path.read_text(encoding=encoding))
            return self._result(info, data=data, text=str(data))
        if fmt == "pdf":
            fitz = self._optional_import("fitz", "pdf", "PyMuPDF")
            with fitz.open(file_path) as document:
                pages = [page.get_text() for page in document]
                metadata = dict(document.metadata or {})
            return self._result(info, text="\n".join(pages),
                                metadata={"pages": len(pages), "document": metadata})
        if fmt == "docx":
            docx = self._optional_import("docx", "word", "python-docx")
            document = docx.Document(file_path)
            paragraphs = [p.text for p in document.paragraphs if p.text]
            tables = [[[cell.text for cell in row.cells] for row in table.rows]
                      for table in document.tables]
            return self._result(info, text="\n".join(paragraphs), tables=tables)
        if fmt == "xlsx":
            openpyxl = self._optional_import("openpyxl", "excel", "openpyxl")
            workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            sheets = {}
            try:
                for sheet in workbook.worksheets:
                    sheets[sheet.title] = [list(row) for row in sheet.iter_rows(values_only=True)]
            finally:
                workbook.close()
            return self._result(info, data=sheets, metadata={"sheets": list(sheets)})
        if fmt == "pptx":
            pptx = self._optional_import("pptx", "powerpoint", "python-pptx")
            presentation = pptx.Presentation(file_path)
            slides = [[shape.text for shape in slide.shapes
                       if getattr(shape, "has_text_frame", False)]
                      for slide in presentation.slides]
            return self._result(info, text="\n".join("\n".join(s) for s in slides),
                                metadata={"slides": len(slides)})
        raise ValueError(f"Loading is not implemented for format: {fmt}")

    @staticmethod
    def _optional_import(module: str, extra: str, package: str) -> Any:
        try:
            return __import__(module)
        except ImportError as exc:
            raise ImportError(f"This format requires {package}. Install it with: "
                              f"pip install 'fileops[{extra}]'") from exc

    @staticmethod
    def _result(info: FileInfo, *, text: str = "", data: Any = None,
                tables: list[Any] | None = None,
                metadata: dict[str, Any] | None = None) -> FileResult:
        return FileResult(path=info.path, filename=info.filename, format=info.format,
                          text=text, data=data, tables=tables or [], metadata=metadata or {})
