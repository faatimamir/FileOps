"""Shared result models returned by FileOps."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class FileInfo:
    """Basic information about a file."""
    path: Path
    filename: str
    extension: str
    format: str
    mime_type: str
    size: int


@dataclass(slots=True)
class FileResult:
    """Normalized extraction result with format-specific data preserved."""
    path: Path
    filename: str
    format: str
    text: str = ""
    data: Any = None
    tables: list[Any] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly representation of the result."""
        return {"filename": self.filename, "format": self.format, "text": self.text,
                "data": self.data, "tables": self.tables, "metadata": self.metadata,
                "warnings": self.warnings}
