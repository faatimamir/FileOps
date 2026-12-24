"""PDF operations backed by optional PyMuPDF."""

from pathlib import Path
from typing import Iterable


def _fitz():
    try:
        import fitz
    except ImportError as exc:
        raise ImportError("PDF operations require PyMuPDF. Install with: pip install 'fileops[pdf]'") from exc
    return fitz


def extract_pdf_pages(path: str | Path) -> list[dict[str, object]]:
    """Extract text and page metadata while retaining 1-based page numbers."""
    fitz = _fitz()
    pages = []
    with fitz.open(path) as document:
        for index, page in enumerate(document):
            pages.append({"page": index + 1, "text": page.get_text(),
                          "width": page.rect.width, "height": page.rect.height})
    return pages


def merge_pdfs(inputs: Iterable[str | Path], output: str | Path) -> Path:
    """Merge PDF files in the supplied order."""
    fitz = _fitz()
    sources = [Path(item) for item in inputs]
    if not sources:
        raise ValueError("At least one input PDF is required.")
    for source in sources:
        if source.suffix.lower() != ".pdf" or not source.is_file():
            raise ValueError(f"Not an existing PDF file: {source}")
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    merged = fitz.open()
    try:
        for source in sources:
            with fitz.open(source) as document:
                merged.insert_pdf(document)
        merged.save(destination)
    finally:
        merged.close()
    return destination


def split_pdf(path: str | Path, output_dir: str | Path) -> list[Path]:
    """Write each PDF page to its own file and return the created paths."""
    fitz = _fitz()
    source = Path(path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    outputs = []
    with fitz.open(source) as document:
        for index in range(len(document)):
            page_document = fitz.open()
            try:
                page_document.insert_pdf(document, from_page=index, to_page=index)
                target = destination / f"{source.stem}_page_{index + 1}.pdf"
                page_document.save(target)
                outputs.append(target)
            finally:
                page_document.close()
    return outputs


def rotate_pdf(path: str | Path, output: str | Path, *, degrees: int = 90,
               pages: Iterable[int] | None = None) -> Path:
    """Rotate all pages or selected 1-based page numbers."""
    if degrees % 90 != 0:
        raise ValueError("Rotation must be a multiple of 90 degrees.")
    fitz = _fitz()
    source, destination = Path(path), Path(output)
    selected = set(pages) if pages is not None else None
    with fitz.open(source) as document:
        for index, page in enumerate(document, start=1):
            if selected is None or index in selected:
                page.set_rotation((page.rotation + degrees) % 360)
        destination.parent.mkdir(parents=True, exist_ok=True)
        document.save(destination)
    return destination
