"""Defensive checks for untrusted file uploads."""
from __future__ import annotations
import shutil, subprocess, zipfile
from pathlib import Path
from typing import Any
from fileops.intelligence import detect_file_type

def inspect_upload(path: str | Path, *, max_size_bytes: int = 25*1024*1024,
                   max_archive_members: int = 2000, max_uncompressed_bytes: int = 250*1024*1024,
                   max_compression_ratio: float = 100.0, reject_symlinks: bool = True,
                   scan_clamav: bool = False, clamav_timeout: int = 30) -> dict[str, Any]:
    """Check size, content/extension agreement, archive limits and risky markers."""
    p=Path(path); r={"path":str(p),"valid":False,"problems":[],"warnings":[],"checks":{}}
    if not p.exists() or not p.is_file():
        r["problems"].append("Upload is not a regular file."); return r
    if reject_symlinks and p.is_symlink():
        r["problems"].append("Symbolic-link uploads are not accepted."); return r
    size=p.stat().st_size; r["size_bytes"]=size
    r["checks"]["size_limit"]=size<=max_size_bytes
    if size>max_size_bytes: r["problems"].append(f"File exceeds the {max_size_bytes}-byte size limit.")
    try:
        detected=detect_file_type(p); r["file_type"]=detected
        r["checks"]["extension_match"]=not detected["extension_mismatch"]
        if detected["extension_mismatch"]: r["problems"].append(detected["extension_mismatch_reason"])
        if detected["mime_mismatch"]: r["warnings"].append("Filename MIME type differs from detected content.")
    except (OSError,ValueError) as exc: r["problems"].append(f"Could not inspect file type: {exc}")
    if zipfile.is_zipfile(p):
        try:
            with zipfile.ZipFile(p) as z:
                items=z.infolist(); total=sum(x.file_size for x in items)
                ratio=max((x.file_size/max(x.compress_size,1) for x in items),default=1.0)
                encrypted=any(x.flag_bits&1 for x in items)
                unsafe=[x.filename for x in items if Path(x.filename.replace("\\","/")).is_absolute()
                        or ".." in Path(x.filename.replace("\\","/")).parts]
                r["archive"]={"members":len(items),"uncompressed_bytes":total,
                    "max_compression_ratio":round(ratio,2),"encrypted_members":encrypted,"unsafe_paths":unsafe[:20]}
                if len(items)>max_archive_members: r["problems"].append("Archive contains too many entries.")
                if total>max_uncompressed_bytes: r["problems"].append("Archive expands beyond the allowed size.")
                if ratio>max_compression_ratio: r["problems"].append("Archive has a suspicious compression ratio.")
                if encrypted: r["warnings"].append("Archive contains encrypted members.")
                if unsafe: r["problems"].append("Archive contains path traversal filenames.")
                r["checks"]["archive_limits"]=not any(x.startswith("Archive ") for x in r["problems"])
        except (OSError,zipfile.BadZipFile,RuntimeError) as exc:
            r["problems"].append(f"Archive integrity check failed: {exc}")
    if p.suffix.lower() in {".pdf",".docm",".xlsm",".pptm"}:
        with p.open("rb") as f: sample=f.read(min(size,8*1024*1024))
        markers=[m.decode("ascii") for m in (b"/JavaScript",b"/JS",b"/OpenAction",b"/EmbeddedFile",b"vbaProject.bin") if m in sample]
        if markers:
            r["active_content_markers"]=markers
            r["warnings"].append("Potential active or embedded content requires review.")
    if scan_clamav:
        scanner=shutil.which("clamscan")
        if not scanner:
            r["problems"].append("ClamAV requested but clamscan is not installed."); r["checks"]["clamav"]=False
        else:
            try:
                scan=subprocess.run([scanner,"--no-summary",str(p)],capture_output=True,text=True,timeout=clamav_timeout)
                r["checks"]["clamav"]=scan.returncode==0; r["clamav_output"]=(scan.stdout or scan.stderr).strip()
                if scan.returncode==1: r["problems"].append("ClamAV reported a detection.")
                elif scan.returncode!=0: r["problems"].append("ClamAV scan did not complete successfully.")
            except subprocess.TimeoutExpired:
                r["checks"]["clamav"]=False; r["problems"].append("ClamAV scan timed out.")
    r["valid"]=not r["problems"]
    return r
