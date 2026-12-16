"""Member 1 (bonus, slide 7): evidence attachments on a test result.

- Upload on the run page (PM and QA, checked in access.RULES). Archived projects: 409.
- Limits: at most 5 MB; only PNG, JPEG, GIF, WebP, PDF, TXT and LOG. The type is checked
  from the file's first bytes, not only its name.
- Files are stored in RustFS (storage.py), so they survive restarts.
- Download goes through the app (members only, checked in access.py) with safe headers,
  so a file can never run as a web page in the browser.
"""
import uuid

from flask import Blueprint, Response, abort, flash, g, redirect, request, url_for
from werkzeug.utils import secure_filename

from . import storage
from .db import db
from .models import Attachment, TestRun
from .plans import _get_or_404, _not_archived

bp = Blueprint("evidence", __name__)

MAX_BYTES = 5 * 1024 * 1024


def _is_text(data):
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return b"\x00" not in data


def _is_jpeg(data):
    return data.startswith(b"\xff\xd8\xff")


# extension -> (content type to store and serve, check of the first bytes)
ALLOWED = {
    ".png": ("image/png", lambda d: d.startswith(b"\x89PNG\r\n\x1a\n")),
    ".jpg": ("image/jpeg", _is_jpeg),
    ".jpeg": ("image/jpeg", _is_jpeg),
    ".gif": ("image/gif", lambda d: d[:6] in (b"GIF87a", b"GIF89a")),
    ".webp": ("image/webp", lambda d: d[:4] == b"RIFF" and d[8:12] == b"WEBP"),
    ".pdf": ("application/pdf", lambda d: d.startswith(b"%PDF-")),
    ".txt": ("text/plain; charset=utf-8", _is_text),
    ".log": ("text/plain; charset=utf-8", _is_text),
}


@bp.app_context_processor
def storage_status():
    return {"evidence_storage_ready": storage.configured(), "evidence_max_mb": MAX_BYTES // 1048576}


def check_file(filename, data):
    """Returns (extension, content type, error message or None)."""
    name = filename.lower()
    extension = name[name.rfind("."):] if "." in name else ""
    if extension not in ALLOWED:
        return extension, None, "Only PNG, JPEG, GIF, WebP, PDF, TXT and LOG files are allowed."
    if not data:
        return extension, None, "The file is empty."
    if len(data) > MAX_BYTES:
        return extension, None, f"The file is larger than {MAX_BYTES // 1048576} MB."
    content_type, looks_right = ALLOWED[extension]
    if not looks_right(data):
        return extension, None, f"This file is not really a {extension[1:].upper()} file."
    return extension, content_type, None


def _back(run):
    return redirect(url_for("testing.run_detail", run_id=run.id))


@bp.route("/runs/<int:run_id>/evidence", methods=["POST"])
def evidence_upload(run_id):
    run = _get_or_404(TestRun, run_id)
    _not_archived(run.test_case.project)
    if not storage.configured():
        flash("File storage is not set up, so evidence cannot be uploaded yet.")
        return _back(run)
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        flash("Choose a file first.")
        return _back(run)
    data = upload.stream.read(MAX_BYTES + 1)
    extension, content_type, error = check_file(upload.filename, data)
    if error:
        flash(error)
        return _back(run)
    key = f"runs/{run.id}/{uuid.uuid4().hex}{extension}"
    try:
        storage.put_object(key, data, content_type)
    except storage.StorageError:
        flash("The file could not be saved. Try again in a minute.")
        return _back(run)
    name = (secure_filename(upload.filename) or f"evidence{extension}")[-120:]
    db.session.add(Attachment(run=run, filename=name, content_type=content_type, size=len(data),
                              object_key=key, uploaded_by=g.user.username))
    db.session.commit()
    flash(f"{name} attached as evidence.")
    return _back(run)


@bp.route("/evidence/<int:attachment_id>")
def evidence_file(attachment_id):
    attachment = _get_or_404(Attachment, attachment_id)
    try:
        data = storage.get_object(attachment.object_key) if storage.configured() else None
    except storage.StorageError:
        abort(503, description="File storage is not reachable right now.")
    if data is None:
        abort(404)
    disposition = "inline" if attachment.is_image else "attachment"
    return Response(data, content_type=attachment.content_type, headers={
                        "Content-Disposition": f'{disposition}; filename="{attachment.filename}"',
                        "X-Content-Type-Options": "nosniff",
                        "Content-Security-Policy": "default-src 'none'; sandbox",
                        "Cache-Control": "private, no-store",
                    })
