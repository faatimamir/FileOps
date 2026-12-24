"""Chatbot/RAG upload boundary: reject files before extraction or indexing.

The endpoint uses FastAPI for illustration. Keep the validation function
framework-independent so the same policy can be called from another API.
"""
from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile

from fileops import inspect_upload

app = FastAPI()
MAX_BYTES = 15 * 1024 * 1024
ALLOWED = {".pdf", ".docx", ".txt", ".md", ".csv", ".json"}
QUARANTINE = Path("chatbot_quarantine")
ACCEPTED = Path("chatbot_documents")
QUARANTINE.mkdir(parents=True, exist_ok=True)
ACCEPTED.mkdir(parents=True, exist_ok=True)


def validate_for_rag(path: Path) -> dict[str, Any]:
    """Central policy used by every chatbot upload route."""
    return inspect_upload(
        path,
        max_size_bytes=MAX_BYTES,
        max_archive_members=500,
        max_uncompressed_bytes=100 * 1024 * 1024,
        max_archive_entry_bytes=40 * 1024 * 1024,
        max_compression_ratio=80,
        allowed_extensions=ALLOWED,
        reject_mime_mismatch=True,
        check_integrity=True,
        scan_clamav=True,
    )


@app.post("/chat/sessions/{session_id}/documents")
async def add_chat_document(session_id: str, file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(status_code=415, detail="Unsupported document type.")

    handle = tempfile.NamedTemporaryFile(
        mode="wb", suffix=suffix, prefix="chat-upload-", dir=QUARANTINE, delete=False
    )
    staged = Path(handle.name)
    total = 0
    try:
        with handle:
            while chunk := await file.read(1024 * 1024):
                total += len(chunk)
                if total > MAX_BYTES:
                    raise HTTPException(status_code=413, detail="Document is too large.")
                handle.write(chunk)

        report = validate_for_rag(staged)
        if not report["valid"]:
            raise HTTPException(
                status_code=422,
                detail={"message": "Document failed upload checks.",
                        "problems": report["problems"],
                        "warnings": report["warnings"]},
            )

        document_id = uuid.uuid4().hex
        accepted_path = ACCEPTED / f"{document_id}{suffix}"
        os.replace(staged, accepted_path)

        # Enqueue an isolated background job with accepted_path, session_id and
        # document_id. The worker should re-check access to the session, enforce
        # parser time/memory limits, extract text, then index the chunks.
        return {"accepted": True, "document_id": document_id, "session_id": session_id}
    finally:
        staged.unlink(missing_ok=True)
        await file.close()
