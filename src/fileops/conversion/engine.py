"""Conversions between formats supported by the core loaders."""

import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def _records(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list) and all(isinstance(item, dict) for item in data):
        return data
    if isinstance(data, dict):
        return [{"key": key, "value": value} for key, value in data.items()]
    raise ValueError("This conversion requires a list of objects or a JSON object.")


def convert_file(source: str | Path, destination: str | Path, *, overwrite: bool = False) -> Path:
    """Convert supported structured/text formats based on source and destination extensions."""
    from fileops import FileOps

    source_path, target_path = Path(source), Path(destination)
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    if target_path.exists() and not overwrite:
        raise FileExistsError(f"Destination already exists: {target_path}")
    source_ext, target_ext = source_path.suffix.lower(), target_path.suffix.lower()
    result = FileOps().load(source_path)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_ext == ".json":
        payload = result.data if result.data is not None else {"text": result.text}
        target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    elif target_ext == ".jsonl":
        rows = result.data if isinstance(result.data, list) else _records(result.data)
        target_path.write_text("".join(json.dumps(row, ensure_ascii=False, default=str) + "\n"
                                       for row in rows), encoding="utf-8")
    elif target_ext in {".csv", ".tsv"}:
        rows = _records(result.data)
        headers = list(dict.fromkeys(key for row in rows for key in row))
        delimiter = "\t" if target_ext == ".tsv" else ","
        with target_path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=headers, delimiter=delimiter)
            if headers:
                writer.writeheader()
                writer.writerows(rows)
    elif target_ext == ".xml":
        root = ET.Element("root")
        payload = result.data if result.data is not None else {"text": result.text}
        if isinstance(payload, list):
            for item in payload:
                record = ET.SubElement(root, "item")
                if isinstance(item, dict):
                    for key, value in item.items():
                        ET.SubElement(record, str(key)).text = str(value)
                else:
                    record.text = str(item)
        elif isinstance(payload, dict):
            for key, value in payload.items():
                ET.SubElement(root, str(key)).text = str(value)
        else:
            root.text = str(payload)
        ET.ElementTree(root).write(target_path, encoding="utf-8", xml_declaration=True)
    elif target_ext in {".txt", ".md"}:
        target_path.write_text(result.text or json.dumps(result.data, ensure_ascii=False, indent=2, default=str),
                               encoding="utf-8")
    else:
        raise ValueError(f"Conversion to {target_ext or '<no extension>'} is not supported.")
    return target_path
