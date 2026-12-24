"""Execute the Colab cookbooks in a clean CI environment.

The package is installed from the checked-out source before execution. Colab-only
file pickers/downloads are stubbed so non-interactive examples can run in CI.
"""
from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
COOKBOOKS = ROOT / "cookbooks"


def install_colab_stub() -> None:
    google = sys.modules.setdefault("google", types.ModuleType("google"))
    colab = types.ModuleType("google.colab")
    files = types.SimpleNamespace(
        upload=lambda: {},
        download=lambda *_args, **_kwargs: None,
    )
    colab.files = files
    google.colab = colab
    sys.modules["google.colab"] = colab
    sys.modules["google.colab.files"] = files


def main() -> None:
    # Keep the main CI run fast; Office-to-PDF is tested separately where LibreOffice is installed.
    os.environ["FILEOPS_SKIP_OFFICE_PDF"] = "1"
    install_colab_stub()
    notebooks = sorted(COOKBOOKS.glob("*.ipynb"))
    if not notebooks:
        raise SystemExit("No cookbook notebooks found.")

    for path in notebooks:
        notebook = nbformat.read(path, as_version=4)
        # Add stable IDs for current and future nbformat validators.
        for index, cell in enumerate(notebook.cells):
            if not cell.get("id"):
                cell["id"] = f"{path.stem.replace('-', '')}-{index:03d}"
        # CI installs the checked-out package with all extras. Avoid replacing
        # it with the published/default-branch package from inside a notebook.
        for cell in notebook.cells:
            if cell.cell_type == "code" and cell.source.lstrip().startswith("%pip install"):
                cell.source = "# Dependencies are installed by the CI workflow.\n"
        bootstrap = nbformat.v4.new_code_cell(
            "\n".join(
                [
                    "import sys, types",
                    "google = sys.modules.setdefault('google', types.ModuleType('google'))",
                    "colab = types.ModuleType('google.colab')",
                    "colab.files = types.SimpleNamespace(upload=lambda: {}, download=lambda *_a, **_k: None)",
                    "google.colab = colab",
                    "sys.modules['google.colab'] = colab",
                ]
            )
        )
        notebook.cells.insert(0, bootstrap)
        client = NotebookClient(
            notebook,
            timeout=600,
            kernel_name="python3",
            allow_errors=False,
            resources={"metadata": {"path": str(ROOT)}},
        )
        client.execute()
        print(f"PASS: {path.relative_to(ROOT)} ({len(notebook.cells)} cells executed)")

    print(f"Executed all {len(notebooks)} cookbook notebooks successfully.")


if __name__ == "__main__":
    main()
