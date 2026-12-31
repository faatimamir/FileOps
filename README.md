# FileOps

**A unified Python toolkit for detecting, reading, extracting, validating, transforming, and exporting files.**

FileOps provides one consistent Python interface for common file workflows. Its supported Python parsers and conversion dependencies are installed with the package, so users do not need to install format-specific libraries separately.

> **Status:** Alpha (0.1.0). APIs and supported formats may change before 1.0.

## Installation

Install FileOps and its supported Python format dependencies in one command:

```bash
pip install fileops-toolkit
```

For Google Colab or a direct GitHub install:

```python
%pip install -q fileops-toolkit
```

The default installation includes Excel, PDF, Word, PowerPoint, YAML, Parquet, Markdown conversion and JSON Schema support. You do not need to install those Python libraries separately. Development tools are available with `pip install -e ".[dev]"`.

The PyPI distribution is named `fileops-toolkit`, while the Python package you import is named `fileops`:

```python
from fileops import FileOps
```

For the latest development version directly from GitHub, use:

```bash
pip install "git+https://github.com/faatimamir/FileOps.git"
```

## Quick start

```python
from fileops import FileOps

ops = FileOps()

# Inspect and load one file
info = ops.inspect("report.pdf")
result = ops.load("report.pdf")
print(info.format, info.size)
print(result.text)

# Process a directory; failures are collected without stopping the batch
batch = ops.load_many(["./incoming"], recursive=True, pattern="*.pdf")
print(batch.succeeded, batch.failed)

# Validate that a file can be parsed
print(ops.validate("records.json"))

# Convert supported structured formats
ops.convert(
    "records.json",
    "records.csv",
    # overwrite=True,  # Uncomment and set to True to replace an existing output.
)
```

## Modules

### 1. Core file processing

- Extension-based format detection and MIME type lookup
- File inspection: size, name, extension, and detected format
- Unified loading interface
- Batch loading of files and directories
- Recursive directory processing and filename patterns
- Per-file error collection or fail-fast mode
- Basic parse validation

### 2. Document processing

- PDF text extraction with page-level text and dimensions
- PDF page splitting and merging
- PDF page rotation, including selected pages
- DOCX paragraph and table extraction
- PPTX slide text extraction
- PDF, Word, and PowerPoint parsers are included in the default installation

```python
from fileops import extract_pdf_pages, merge_pdfs, split_pdf, rotate_pdf

pages = extract_pdf_pages("report.pdf")
merge_pdfs(["part-1.pdf", "part-2.pdf"], "combined.pdf")
split_pdf("report.pdf", "pages/")
rotate_pdf("report.pdf", "rotated.pdf", degrees=90)
```

### 3. Spreadsheet and data processing

- Read XLSX worksheets as records using the first row as headers
- Write one or multiple worksheets
- Clean whitespace, remove empty rows, and deduplicate records
- Filter records with Python predicates
- Compare datasets by a unique key (added, removed, and changed rows)
- Merge CSV files with matching headers

```python
from fileops import clean_rows, compare_rows, read_excel, write_excel

sheets = read_excel("workbook.xlsx")
cleaned = clean_rows(sheets["Sheet1"], deduplicate=True)
write_excel({"Cleaned": cleaned}, "cleaned.xlsx")

changes = compare_rows(old_records, new_records, key="record_id")
```

### 4. Conversion and transformation

The converter supports JSON, JSONL, CSV, TSV, XML, TXT, Markdown, YAML, XLSX and Parquet workflows where the input can be represented by the selected output format. PDF and DOCX can be extracted to text through the unified loader. DOCX/PPTX to PDF uses LibreOffice.

```python
ops.convert("records.json", "records.csv")
ops.convert("source.xml", "source.json")
ops.convert("report.pdf", "report.txt")
```

Conversion is explicit rather than universal: unsupported or ambiguous conversions raise a clear error. Existing destination files are protected by default (`overwrite=False`). Leave the `overwrite=True` line commented out (or pass `overwrite=False`) to keep an existing destination file. Uncomment it and set `overwrite=True` only when you intentionally want to replace that file.

## Supported formats

| Format | Current capability |
|---|---|
| TXT, Markdown | Read text |
| JSON, JSONL | Parse structured data |
| CSV, TSV | Read tabular records |
| HTML, XML | Extract text; XML can convert to JSON |
| YAML | Parse YAML files |
| PDF | Extract text and page information; merge, split, rotate |
| DOCX | Extract paragraphs and tables |
| XLSX | Read and write worksheets |
| PPTX | Extract slide text |

Legacy binary Office formats (DOC, XLS, PPT), OCR, archive extraction, and audio/image processing are outside the current scope.

## CLI

```bash
fileops inspect report.pdf
fileops extract report.pdf --output report.json
fileops batch ./incoming --recursive --pattern "*.pdf"
fileops convert records.json records.csv
```

## Development

```bash
git clone https://github.com/faatimamir/FileOps.git
cd FileOps
python -m venv .venv
pip install -e ".[dev]"
pytest
```

## Security

Treat files from untrusted sources as untrusted input. Applications should set file-size limits, validate input paths, and apply appropriate access controls when exposing file processing through a service.

## License

MIT. See [LICENSE](LICENSE).

## Links

- [GitHub repository](https://github.com/faatimamir/FileOps)
- [PyPI package](https://pypi.org/project/fileops-toolkit/)
- [Issues](https://github.com/faatimamir/FileOps/issues)


## Extended conversion tools

FileOps also supports Excel to CSV, JSON and Parquet; CSV to Excel and JSON; JSON to XML and YAML; XML to JSON; HTML to Markdown; Markdown to HTML; and DOCX/PPTX to PDF through LibreOffice.

For a multi-sheet Excel workbook, JSON output includes every sheet. CSV and Parquet require a selected sheet:

~~~python
ops.convert("workbook.xlsx", "all-sheets.json")
ops.convert("workbook.xlsx", "sales.csv", sheet_name="Sales")
ops.convert("workbook.xlsx", "sales.parquet", sheet_name="Sales")
ops.convert("document.docx", "document.pdf")
~~~

The Python dependencies for these conversions are included in the default installation. DOCX/PPTX to PDF additionally requires LibreOffice installed and available as libreoffice or soffice on PATH.

Combine multiple inputs into one output while preserving source filenames:

~~~python
from fileops import combine_files

combine_files(["part1.csv", "part2.csv"], "combined.json")
combine_files(["chapter1.docx", "chapter2.docx"], "book.md")
~~~

Supported combined outputs are JSON, JSONL, CSV, TSV, TXT and Markdown.

Custom conversion pipelines can chain built-in extensions or user functions:

~~~python
from fileops import ConversionPipeline

pipeline = ConversionPipeline([".json", ".csv"])
pipeline.run("source.json", "output.csv")

def uppercase(source, destination):
    destination.write_text(source.read_text(encoding="utf-8").upper(), encoding="utf-8")
    return destination

ConversionPipeline([uppercase]).run("input.txt", "output.txt")
~~~


## File intelligence and upload validation

The intelligence module checks file contents instead of trusting the filename alone. It provides signature-based type detection, extension/MIME mismatch warnings, basic corruption and truncation checks, SHA-256 duplicate detection, filesystem metadata, text encoding guesses, JSON Schema validation, custom validation rules, file comparisons and JSON processing reports.

~~~python
from fileops import (
    detect_file_type, validate_file, find_duplicates,
    compare_files, processing_report,
)

# Inspect the actual content type and compare it with the extension.
print(detect_file_type("incoming/report.pdf"))

# Validate before passing an upload to the rest of your application.
result = validate_file("incoming/upload.pdf", max_size_bytes=10_000_000)
if not result["valid"]:
    print("Reject upload:", result["problems"])

# Optional JSON Schema validation.
schema = {
    "type": "object",
    "required": ["name", "email"],
    "properties": {
        "name": {"type": "string"},
        "email": {"type": "string", "format": "email"},
    },
}
result = validate_file("incoming/user.json", json_schema=schema)

# Custom rules receive the path and basic inspection information.
result = validate_file(
    "incoming/upload.txt",
    rules=[lambda path, info: "Unexpected file size" if path.stat().st_size > 500_000 else True],
)

print(find_duplicates(["a.pdf", "copy.pdf", "data.csv"]))
print(compare_files("old.json", "new.json"))
report = processing_report(["incoming/a.pdf", "incoming/b.json"])
~~~

JSON Schema support is included in the default installation. The CLI can create a report:

~~~bash
fileops audit incoming/* --output upload-report.json --max-size 10000000
~~~

These checks help an application reject mismatched, malformed, truncated, oversized or duplicate uploads before parsing or indexing them. They are validation signals, not a malware scanner or a guarantee that a file is safe. Keep size limits, authentication, isolated parsing, timeouts and malware scanning where your threat model requires them.


## Production processing

### Upload inspection

~~~python
from fileops import inspect_upload

report = inspect_upload(
    "uploads/incoming.zip",
    max_size_bytes=20_000_000,
    max_uncompressed_bytes=100_000_000,
    scan_clamav=True,  # requires clamscan installed on the host
)
if not report["valid"]:
    raise ValueError(report["problems"])
~~~

Checks include size, content/extension mismatches, ZIP entry counts, expanded size,
compression ratios, encrypted entries and archive path traversal names. Selected active
content markers are reported for review. ClamAV scanning is optional and requires its
command-line scanner. These checks are defense-in-depth, not a sandbox or a guarantee
that a file is safe. Isolate parsers and enforce limits at the application boundary.

### Streaming large files

~~~python
from fileops import iter_csv, iter_jsonl, write_jsonl

for chunk in iter_csv("large.csv", chunk_size=5000):
    process(chunk)

for chunk in iter_jsonl("events.jsonl", chunk_size=2000):
    process(chunk)
~~~

Progress callbacks receive the number of processed records. Return False to cancel.

### Custom processing pipelines

~~~python
from fileops import ProcessingPipeline

def normalize(source, destination):
    destination.write_text(
        source.read_text(encoding="utf-8").strip().lower(),
        encoding="utf-8",
    )
    return destination

result = ProcessingPipeline([normalize]).run("raw.txt", "clean.txt")
print(result.succeeded, result.steps)
~~~

## Upload security integrations

Call FileOps after streaming the request to a server-generated temporary file and
before saving it as an accepted document, parsing it, or sending it to a RAG index.
The examples are standalone reference implementations:

- [FastAPI upload endpoint](examples/fastapi_upload.py)
- [Django upload view](examples/django_upload.py)
- [Chatbot/RAG upload endpoint](examples/chatbot_upload.py)

A minimal validation policy:

~~~python
from fileops import inspect_upload

report = inspect_upload(
    staged_path,
    max_size_bytes=20 * 1024 * 1024,
    allowed_extensions={".pdf", ".docx", ".xlsx", ".csv", ".txt", ".json"},
    reject_mime_mismatch=True,
    check_integrity=True,
    scan_clamav=True,  # requires ClamAV's clamscan executable on the host
)
if not report["valid"]:
    reject_upload(report["problems"])
~~~

inspect_upload checks the actual file signature against its extension, optional
extension allow-lists, filename MIME mismatches, format-level corruption/truncation,
and ZIP expansion limits. It also rejects encrypted ZIP entries, unsafe archive
paths, archive symlink entries and oversized members. Selected active-content
markers are reported as warnings for review. ClamAV is optional; when requested,
a missing scanner, detection, or scan error fails closed.

**Deployment requirements:** enforce request-body limits at the reverse proxy and
application server as well as in the endpoint; stream uploads rather than reading
the entire body into memory; use server-generated storage names; keep quarantine
and accepted storage outside the web root; and parse documents in isolated workers
with CPU, memory, time and filesystem limits. Re-check user/session authorization
before associating an accepted file with a chatbot conversation. Do not trust
client-provided filenames or MIME headers.

These checks reduce malformed and risky uploads, but do not prove that a file is
safe. Signature checks can be bypassed by polyglot files, active-content heuristics
are incomplete, and antivirus scanning depends on the scanner and its definitions.
FileOps is not a malware sandbox or an antivirus replacement.



## Google Colab cookbooks

Try FileOps in your browser with these step-by-step notebooks. Each notebook installs FileOps from this repository and includes runnable examples.

| Cookbook | What you'll learn |
|---|---|
| Getting started | Install FileOps, inspect files, load content and validate inputs |
| CSV and Excel | Clean, filter, profile, compare and export spreadsheet data |
| PDF, Word and PowerPoint | Extract document text and work with PDF pages |
| File conversion | Convert structured formats and combine multiple inputs |
| Validation and uploads | Inspect file signatures, validate JSON and check uploads before processing |

Open a notebook directly in Google Colab:

- [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/faatimamir/FileOps/blob/master/cookbooks/01-getting-started.ipynb) [Getting started](cookbooks/01-getting-started.ipynb)
- [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/faatimamir/FileOps/blob/master/cookbooks/02-spreadsheets.ipynb) [CSV and Excel](cookbooks/02-spreadsheets.ipynb)
- [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/faatimamir/FileOps/blob/master/cookbooks/03-documents.ipynb) [PDF, Word and PowerPoint](cookbooks/03-documents.ipynb)
- [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/faatimamir/FileOps/blob/master/cookbooks/04-conversion.ipynb) [File conversion](cookbooks/04-conversion.ipynb)
- [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/faatimamir/FileOps/blob/master/cookbooks/05-validation-and-uploads.ipynb) [Validation and uploads](cookbooks/05-validation-and-uploads.ipynb)

The notebooks use temporary Colab storage. Upload your own sample files when prompted, and download any outputs you want to keep before the runtime ends.
