# Changelog

## 0.1.0 - 2026-12-23

Initial development release.

- Added a unified FileOps entry point, result models, inspection and format detection.
- Added loaders for TXT, Markdown, JSON, JSONL, CSV, TSV, HTML, XML, YAML, PDF, DOCX, XLSX and PPTX.
- Added PDF page operations, spreadsheet helpers, file conversion and multi-file combination.
- Added file intelligence, signature and integrity checks, upload inspection, streaming helpers and processing pipelines.
- Added FastAPI, Django and chatbot/RAG upload examples, plus five Google Colab cookbooks.
- Included supported Python parser and conversion dependencies in the default installation; install them with `pip install fileops`.
- Kept development tools in the `dev` extra (`pip install -e ".[dev]"`).
- DOCX/PPTX-to-PDF conversion requires LibreOffice as an external system dependency.
- Optional ClamAV scanning requires the ClamAV command-line scanner on the host.
