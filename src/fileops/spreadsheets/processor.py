"""Spreadsheet and tabular data helpers."""

import csv
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence


def _openpyxl():
    try:
        import openpyxl
    except ImportError as exc:
        raise ImportError("FileOps is missing its required openpyxl dependency. Reinstall with: pip install --upgrade fileops") from exc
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
            for values in [headers, *([record.get(header) for header in headers] for record in rows)]:
                worksheet.append(values)
                # Keep untrusted spreadsheet text as string cells. openpyxl otherwise
                # treats values beginning with "=" as formulas when saving the workbook.
                for cell in worksheet[worksheet.max_row]:
                    if isinstance(cell.value, str) and cell.value.lstrip().startswith(("=", "+", "-", "@")):
                        cell.data_type = "s"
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


def join_rows(left: Iterable[Mapping[str, Any]], right: Iterable[Mapping[str, Any]], *,
              on: str, how: str = "inner", suffixes: tuple[str, str] = ("_left", "_right")) -> list[dict[str, Any]]:
    """Join two record collections on a key; supports inner, left, right and outer joins."""
    if how not in {"inner", "left", "right", "outer"}:
        raise ValueError("how must be inner, left, right, or outer.")
    left_rows, right_rows = [dict(x) for x in left], [dict(x) for x in right]
    index: dict[Any, list[dict[str, Any]]] = {}
    for row in right_rows:
        if on not in row: raise KeyError(f"Missing join key {on!r} in right dataset.")
        index.setdefault(row[on], []).append(row)
    output=[]; matched=set()
    for lrow in left_rows:
        if on not in lrow: raise KeyError(f"Missing join key {on!r} in left dataset.")
        matches=index.get(lrow[on], [])
        if matches:
            matched.add(lrow[on])
            for rrow in matches:
                merged={k:(v if k not in rrow or k==on else f"{k}{suffixes[0]}") for k,v in lrow.items()}
                for key,value in rrow.items():
                    merged[key if key not in merged or key==on else f"{key}{suffixes[1]}"]=value
                output.append(merged)
        elif how in {"left","outer"}: output.append(dict(lrow))
    if how in {"right","outer"}:
        for rrow in right_rows:
            if rrow[on] not in matched:
                output.append(dict(rrow))
    return output


def group_rows(rows: Iterable[Mapping[str, Any]], *, by: str | Sequence[str],
               aggregations: Mapping[str, str]) -> list[dict[str, Any]]:
    """Group records and apply count, sum, mean, min or max aggregations.

    Empty strings and whitespace-only strings are treated as missing values.
    Numeric aggregations ignore missing values and accept numeric strings.
    """
    keys=[by] if isinstance(by,str) else list(by)
    groups: dict[tuple[Any,...], list[dict[str,Any]]] = {}
    for item in rows:
        row=dict(item)
        missing=[key for key in keys if key not in row]
        if missing: raise KeyError(f"Missing group columns: {missing}")
        groups.setdefault(tuple(row[key] for key in keys),[]).append(row)
    result=[]
    for group_key, members in groups.items():
        item=dict(zip(keys,group_key))
        for column, operation in aggregations.items():
            values=[row.get(column) for row in members
                    if row.get(column) is not None
                    and not (isinstance(row.get(column), str) and not row[column].strip())]
            if operation=="count": value=len(values)
            elif operation in {"sum","mean","min","max"}:
                try: numbers=[float(x) for x in values]
                except (TypeError,ValueError) as exc: raise TypeError(f"Column {column!r} is not numeric.") from exc
                if operation=="sum": value=sum(numbers)
                elif operation=="mean": value=sum(numbers)/len(numbers) if numbers else None
                elif operation=="min": value=min(numbers) if numbers else None
                else: value=max(numbers) if numbers else None
            else: raise ValueError(f"Unsupported aggregation: {operation}")
            item[f"{column}_{operation}"]=value
        result.append(item)
    return result


def profile_rows(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Return row count, columns, missing-value counts and simple numeric summaries."""
    records=[dict(row) for row in rows]
    columns=list(dict.fromkeys(key for row in records for key in row))
    profile={}
    for column in columns:
        values=[row.get(column) for row in records]
        present=[value for value in values if value not in (None,"")]
        numeric=[]
        try: numeric=[float(value) for value in present]
        except (TypeError,ValueError): pass
        item={"present":len(present),"missing":len(records)-len(present),
              "unique":len({repr(value) for value in present})}
        if present and len(numeric)==len(present):
            item["numeric"]={"min":min(numeric),"max":max(numeric),"mean":sum(numeric)/len(numeric)}
        profile[column]=item
    return {"row_count":len(records),"columns":columns,"profile":profile}
