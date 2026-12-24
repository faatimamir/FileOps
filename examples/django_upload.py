"""Django view: validate an uploaded file before saving it permanently.

Install: pip install django fileops
"""
from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from fileops import inspect_upload

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".csv", ".txt", ".json"}


@require_POST
def upload_file(request):
    uploaded = request.FILES.get("file")
    if uploaded is None:
        return JsonResponse({"error": "Missing file field."}, status=400)

    suffix = Path(uploaded.name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        return JsonResponse({"error": "File type is not allowed."}, status=415)

    # Django's upload handlers may already have buffered the upload. Enforce
    # an application-level limit too; configure DATA_UPLOAD_MAX_MEMORY_SIZE
    # and FILE_UPLOAD_MAX_MEMORY_SIZE at the web-server/Django boundary.
    if uploaded.size > MAX_UPLOAD_BYTES:
        return JsonResponse({"error": "Upload is too large."}, status=413)

    temp = tempfile.NamedTemporaryFile(
        mode="wb", suffix=suffix, prefix="fileops-", delete=False
    )
    staged = Path(temp.name)
    total = 0
    try:
        with temp:
            for chunk in uploaded.chunks():
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    return JsonResponse({"error": "Upload is too large."}, status=413)
                temp.write(chunk)

        report = inspect_upload(
            staged,
            max_size_bytes=MAX_UPLOAD_BYTES,
            allowed_extensions=ALLOWED_EXTENSIONS,
            reject_mime_mismatch=True,
            check_integrity=True,
            scan_clamav=True,
        )
        if not report["valid"]:
            return JsonResponse(
                {"error": "Upload rejected.", "problems": report["problems"]},
                status=422,
            )

        destination_dir = Path(settings.MEDIA_ROOT) / "accepted"
        destination_dir.mkdir(parents=True, exist_ok=True)
        destination = destination_dir / f"{uuid.uuid4().hex}{suffix}"
        os.replace(staged, destination)

        # Queue parsing/indexing after acceptance; never parse in the request
        # process if documents may be large or hostile.
        return JsonResponse({"accepted": True, "file_id": destination.stem})
    finally:
        staged.unlink(missing_ok=True)
