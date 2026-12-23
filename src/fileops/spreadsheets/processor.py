"""Spreadsheet and tabular data helpers."""

import csv
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence


def _openpyxl():
    try:
        import openpyxl
    except ImportError as exc:
        raise ImportError("Excel operations require openpyxl. Install with: pip install 'fileops[excel]'") from exc
    return openpyxl


def read_excel(path: str | Path, *, sheet_name: str | None = None) -> dict[str, list[dict[str, Any]]] | list[dict[str, Any]]:
    """Read workbook sheets as records, using the first row as column headers."""
    openpyxl = _openpyxl()
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        output = {}
        for sheet in workbook.worksheets:
            rows = sheet.iter_rows(values_only=True)
            headers = next(rows, ())
            names = [str(value) if value is not None else f"column_{i + 1}"
                     for i, value in enumerate(headers)]
            output[sheet.title] = [dict(zip(names, row)) for row in rows
                                   if any(value is not None for value in row)]
    finally:
        workbook.close()
    if sheet_name is not None:
        if sheet_name not in output:
            raise KeyError(f"Worksheet not found: {sheet_name}")
        return output[sheet_name]
    return output


def write_excel(data: Mapping[str, Sequence[Mapping[str, Any]]] | Sequence[Mapping[str, Any]],
                path: str | Path, *, sheet_name: str = "Sheet1") -> Path:
    """Write records to an XLSX workbook. A mapping creates multiple worksheets."""
    openpyxl = _openpyxl()
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    workbook = openpyxl.Workbook()
    workbook.remove(workbook.active)
    sheets = data if isinstance(data, Mapping) else {sheet_name: data}
    for title, records in sheets.items():
        worksheet = workbook.create_sheet(str(title)[:31] or "Sheet")
        rows = list(records)
        headers = list(dict.fromkeys(key for record in rows for key in record))
        if headers:
            worksheet.append(headers)
            for record in rows:
                worksheet.append([record.get(header) for header in headers])
    workbook.save(destination)
    return destination


def clean_rows(rows: Iterable[Mapping[str, Any]], *, strip_strings: bool = True,
               drop_empty: bool = True, deduplicate: bool = False) -> list[dict[str, Any]]:
    """Normalize string whitespace, optionally remove empty rows and duplicates."""
    cleaned = []
    seen = set()
    for row in rows:
        item = {key: (value.strip() if strip_strings and isinstance(value, str) else value)
                for key, value in row.items()}
        if drop_empty and not any(value not in (None, "") for value in item.values()):
            continue
        marker = tuple((key, repr(value)) for key, value in sorted(item.items()))
        if deduplicate and marker in seen:
            continue
        seen.add(marker)
        cleaned.append(item)
    return cleaned


def filter_rows(rows: Iterable[Mapping[str, Any]],
                predicate: Callable[[Mapping[str, Any]], bool]) -> list[dict[str, Any]]:
    """Return copies of rows that satisfy a caller-supplied predicate."""
    return [dict(row) for row in rows if predicate(row)]


def compare_rows(left: Iterable[Mapping[str, Any]], right: Iterable[Mapping[str, Any]],
                 *, key: str) -> dict[str, list[dict[str, Any]]]:
    """Compare datasets by a unique key and return added, removed and changed rows."""
    left_rows, right_rows = [dict(row) for row in left], [dict(row) for row in right]
    left_map, right_map = {}, {}
    for row in left_rows:
        if key not in row:
            raise KeyError(f"Missing comparison key {key!r} in left dataset.")
        if row[key] in left_map:
            raise ValueError(f"Duplicate key value {row[key]!r} in left dataset.")
        left_map[row[key]] = row
    for row in right_rows:
        if key not in row:
            raise KeyError(f"Missing comparison key {key!r} in right dataset.")
        if row[key] in right_map:
            raise ValueError(f"Duplicate key value {row[key]!r} in right dataset.")
        right_map[row[key]] = row
    added = [right_map[k] for k in right_map.keys() - left_map.keys()]
    removed = [left_map[k] for k in left_map.keys() - right_map.keys()]
    changed = [{"key": k, "before": left_map[k], "after": right_map[k]}
               for k in left_map.keys() & right_map.keys() if left_map[k] != right_map[k]]
    return {"added": added, "removed": removed, "changed": changed}


def merge_csv_files(inputs: Iterable[str | Path], output: str | Path, *,
                    encoding: str = "utf-8") -> Path:
    """Append CSV rows with matching headers; reject mismatched schemas."""
    paths = [Path(item) for item in inputs]
    if not paths:
        raise ValueError("At least one CSV input is required.")
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    header = None
    with destination.open("w", encoding=encoding, newline="") as target:
        writer = None
        for path in paths:
            with path.open("r", encoding=encoding, newline="") as source:
                reader = csv.DictReader(source)
                if header is None:
                    header = reader.fieldnames
                    if not header:
                        raise ValueError(f"CSV has no header: {path}")
                    writer = csv.DictWriter(target, fieldnames=header)
                    writer.writeheader()
                elif reader.fieldnames != header:
                    raise ValueError(f"CSV columns do not match: {path}")
                writer.writerows(reader)
    return destination
