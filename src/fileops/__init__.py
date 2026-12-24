"""FileOps: a unified toolkit for working with files."""

from fileops.conversion import ConversionPipeline, combine_files, convert_file
from fileops.core.batch import BatchError, BatchResult
from fileops.core.engine import FileOps
from fileops.core.models import FileInfo, FileResult
from fileops.documents import extract_pdf_pages, merge_pdfs, rotate_pdf, split_pdf
from fileops.spreadsheets import (
    clean_rows, compare_rows, filter_rows, merge_csv_files, read_excel, write_excel,
)

__all__ = [
    "FileOps", "FileInfo", "FileResult", "BatchError", "BatchResult",
    "ConversionPipeline", "combine_files", "convert_file",
    "extract_pdf_pages", "merge_pdfs", "rotate_pdf", "split_pdf",
    "clean_rows", "compare_rows", "filter_rows", "merge_csv_files",
    "read_excel", "write_excel",
]
__version__ = "0.1.0"
