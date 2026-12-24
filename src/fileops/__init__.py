"""FileOps: a unified toolkit for working with files."""

from fileops.conversion import ConversionPipeline, combine_files, convert_file
from fileops.core.batch import BatchError, BatchResult
from fileops.core.engine import FileOps
from fileops.core.models import FileInfo, FileResult
from fileops.documents import extract_pdf_pages, merge_pdfs, rotate_pdf, split_pdf
from fileops.pipelines import PipelineResult, PipelineStepResult, ProcessingPipeline
from fileops.security import inspect_upload
from fileops.streaming import ProcessingCancelled, iter_csv, iter_jsonl, write_csv, write_jsonl
from fileops.intelligence import (
    compare_files, detect_encoding, detect_file_type, extract_metadata,
    find_duplicates, processing_report, validate_file,
)
from fileops.spreadsheets import (
    clean_rows, compare_rows, filter_rows, group_rows, join_rows, merge_csv_files, profile_rows, read_excel, write_excel,
)

__all__ = [
    "FileOps", "FileInfo", "FileResult", "BatchError", "BatchResult",
    "ConversionPipeline", "combine_files", "convert_file",
    "extract_pdf_pages", "merge_pdfs", "rotate_pdf", "split_pdf",
    "clean_rows", "compare_rows", "filter_rows", "group_rows", "join_rows", "merge_csv_files", "profile_rows",
    "read_excel", "write_excel",
    "compare_files", "detect_encoding", "detect_file_type", "extract_metadata",
    "find_duplicates", "processing_report", "validate_file", "inspect_upload",
    "ProcessingCancelled", "iter_csv", "iter_jsonl", "write_csv", "write_jsonl",
    "ProcessingPipeline", "PipelineResult", "PipelineStepResult",
]
__version__ = "0.1.0"
