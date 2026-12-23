# FileOps

**A unified Python toolkit for working with files across formats.**

FileOps aims to give Python applications one consistent interface for identifying, reading, extracting, transforming, validating, and exporting files. Install optional format dependencies only when you need them.

> **Status:** Early development (0.1.0). The API and supported formats may change before 1.0.

## Installation

```bash
pip install fileops
```

Install optional parsers as needed:

```bash
pip install "fileops[pdf,word,excel]"
```

Or install all currently integrated optional parsers:

```bash
pip install "fileops[all]"
```

## Quick start

```python
from fileops import FileOps

ops = FileOps()
info = ops.inspect("report.pdf")
print(info.format, info.mime_type, info.size)

result = ops.load("notes.txt")
print(result.text)
print(result.metadata)
```

## Initial format support

| Format | Support |
|---|---|
| TXT, Markdown | Built-in text extraction |
| JSON, JSONL | Built-in parsing |
| CSV, TSV | Built-in row parsing |
| HTML, XML | Built-in text extraction |
| YAML | Optional PyYAML |
| PDF | Optional PyMuPDF |
| DOCX | Optional python-docx |
| XLSX | Optional openpyxl |
| PPTX | Optional python-pptx |

Legacy binary formats (DOC, XLS, PPT), OCR, archive extraction, and office-to-PDF conversion are not implemented in this initial version.

## Development

```bash
git clone https://github.com/faatimamir/FileOps.git
cd FileOps
python -m venv .venv
pip install -e ".[dev,all]"
pytest
```

## Roadmap

- More document and spreadsheet extraction options
- Metadata and table extraction improvements
- Data cleaning and schema validation
- Batch and directory processing
- Format conversion
- OCR and image processing
- Chunking and metadata-preserving RAG exports
- Expanded CLI workflows

## Security

Treat files from untrusted sources as untrusted input. Applications should set file-size limits, validate inputs, and avoid extracting archives without path-traversal protections.

## License

MIT. See [LICENSE](LICENSE).

## Links

- [GitHub repository](https://github.com/faatimamir/FileOps)
- [Issues](https://github.com/faatimamir/FileOps/issues)
