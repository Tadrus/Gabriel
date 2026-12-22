"""Document / image extraction for evaluation uploads.

``extract_document`` pulls plain text out of ``.txt``/``.md``/``.docx``/``.pdf``
bytes; ``sniff_image_mime`` detects image types from magic bytes only (never
trust the client-supplied MIME for image routing).
"""
from __future__ import annotations

import io
import os

from app.config import EXTRACT_MAX_CHARS
from app.errors import ApiError

_DOC_EXTENSIONS = {".txt", ".md", ".docx", ".pdf"}


def extract_document(filename: str, data: bytes) -> str:
    """Return trimmed plain text from a document upload, or raise ApiError.

    Unsupported extension -> ``invalid_request``; empty scanned PDF ->
    ``invalid_request``; result over ``EXTRACT_MAX_CHARS`` -> ``too_long``.
    """
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in _DOC_EXTENSIONS:
        raise ApiError("invalid_request", 422)
    if ext == ".txt" or ext == ".md":
        text = data.decode("utf-8", errors="replace")
    elif ext == ".docx":
        text = _extract_docx(data)
    elif ext == ".pdf":
        text = _extract_pdf(data)
    else:  # pragma: no cover - guarded above
        raise ApiError("invalid_request", 422)
    text = text.strip()
    if not text and ext == ".pdf":
        raise ApiError("invalid_request", 422)
    if len(text) > EXTRACT_MAX_CHARS:
        raise ApiError("too_long", 422)
    return text


def _extract_docx(data: bytes) -> str:
    import docx

    document = docx.Document(io.BytesIO(data))
    return "\n".join(p.text for p in document.paragraphs)


def _extract_pdf(data: bytes) -> str:
    import fitz

    document = fitz.open(stream=data, filetype="pdf")
    return "\n".join(page.get_text() for page in document)


def sniff_image_mime(data: bytes) -> str | None:
    """Return ``image/jpeg``/``image/png``/``image/webp`` from magic bytes, else None."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None