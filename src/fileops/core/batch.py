"""Batch loading helpers and result containers."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable


@dataclass(slots=True)
class BatchError:
    path: Path
    error_type: str
    message: str


@dataclass(slots=True)
class BatchResult:
    results: list[Any] = field(default_factory=list)
    errors: list[BatchError] = field(default_factory=list)

    @property
    def succeeded(self) -> int:
        return len(self.results)

    @property
    def failed(self) -> int:
        return len(self.errors)


def collect_paths(paths: Iterable[str | Path], *, recursive: bool = False,
                  pattern: str = "*") -> list[Path]:
    """Expand files and directories into a stable, de-duplicated file list."""
    collected: list[Path] = []
    seen: set[Path] = set()
    for item in paths:
        path = Path(item)
        candidates = (path.rglob(pattern) if recursive else path.glob(pattern)) if path.is_dir() else [path]
        for candidate in candidates:
            if candidate.is_file():
                resolved = candidate.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    collected.append(candidate)
    return collected
