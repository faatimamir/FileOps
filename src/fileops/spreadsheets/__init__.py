"""Spreadsheet and tabular data operations."""

from fileops.spreadsheets.processor import (
    clean_rows, compare_rows, filter_rows, merge_csv_files, read_excel, write_excel,
)

__all__ = ["clean_rows", "compare_rows", "filter_rows", "merge_csv_files",
           "read_excel", "write_excel"]
