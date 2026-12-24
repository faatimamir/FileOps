"""FastAPI upload endpoint: validate before storing or parsing.

Install: pip install "fastapi[standard]" fileops
Run: uvicorn examples.fastapi_upload:app --reload
"""
from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile

from fileops import inspect_upload

app = FastAPI()
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".csv", ".txt", ".json"}
UPLOAD_DIR = Path("private_uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


async def stage_upload(upload: UploadFile) -> Path:
    """Stream to a server-generated temporary file with a hard byte limit."""
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="File type is not allowed.")

    handle = tempfile.NamedTemporaryFile(
        mode="wb", suffix=suffix, prefix="fileops-", delete=False
    )
    path = Path(handle.name)
    total = 0
    try:
        with handle:
            while chunk := await upload.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Upload is too large.")
                handle.write(chunk)
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()


@app.post("/uploads")
async def upload_file(file: UploadFile = File(...)):
    staged = await stage_upload(file)
    try:
        report = inspect_upload(
            staged,
            max_size_bytes=MAX_UPLOAD_BYTES,
            allowed_extensions=ALLOWED_EXTENSIONS,
            reject_mime_mismatch=True,
            check_integrity=True,
            scan_clamav=True,  # Optional; install ClamAV and keep it updated.
        )
        if not report["valid"]:
            raise HTTPException(
                status_code=422,
                detail={"message": "Upload rejected.", "problems": report["problems"]},
            )

        # Store under a generated name, never the user-supplied filename.
        stored = UPLOAD_DIR / f"{uuid.uuid4().hex}{staged.suffix}"
        os.replace(staged, stored)

        # Only now enqueue parsing/indexing. Do it in an isolated worker with
        # CPU, memory, time and filesystem limits.
        return {"accepted": True, "file_id": stored.stem}
    finally:
        staged.unlink(missing_ok=True)
