"""File format detection utilities."""

import mimetypes
from pathlib import Path

SUPPORTED_FORMATS = {
    ".txt": "txt", ".md": "markdown", ".markdown": "markdown",
    ".json": "json", ".jsonl": "jsonl", ".csv": "csv", ".tsv": "tsv",
    ".pdf": "pdf", ".docx": "docx", ".xlsx": "xlsx", ".pptx": "pptx",
    ".yaml": "yaml", ".yml": "yaml", ".html": "html", ".htm": "html",
    ".xml": "xml",
}


def detect_format(path: str | Path) -> str:
    """Detect a format from its extension; unknown extensions raise ValueError."""
    extension = Path(path).suffix.lower()
    try:
        return SUPPORTED_FORMATS[extension]
    except KeyError as exc:
        raise ValueError(f"Unsupported file extension: {extension or '<none>'}") from exc


def detect_mime_type(path: str | Path) -> str:
    """Return the best MIME type guess for a file path."""
    mime_type, _ = mimetypes.guess_type(str(path))
    return mime_type or "application/octet-stream"
