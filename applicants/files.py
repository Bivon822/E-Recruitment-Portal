"""Upload naming and validation shared by applicant and application models.

Uploaded files are stored under random names so their URLs cannot be guessed,
and are only served through views that check who is asking (see
``applicants.views.serve_*`` and ``applications.views.download_offer_letter``).
"""

import os
import uuid

from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible

MAX_DOCUMENT_SIZE = 5 * 1024 * 1024  # 5 MB
MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2 MB

# Leading bytes ("magic numbers") for each allowed document type, so that a
# renamed executable or HTML file is rejected even if its extension is allowed.
DOCUMENT_SIGNATURES = {
    "pdf": (b"%PDF",),
    "docx": (b"PK\x03\x04",),
    "doc": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
}


@deconstructible
class RandomUploadPath:
    """``upload_to`` callable that stores files as <folder>/<uuid>.<ext>."""

    def __init__(self, folder):
        self.folder = folder

    def __call__(self, instance, filename):
        ext = os.path.splitext(filename)[1].lower()
        return f"{self.folder}/{uuid.uuid4().hex}{ext}"

    def __eq__(self, other):
        return isinstance(other, RandomUploadPath) and other.folder == self.folder


def validate_document(file):
    """Allow only PDF/DOC/DOCX files up to 5 MB whose content matches the extension."""
    if file.size > MAX_DOCUMENT_SIZE:
        raise ValidationError("File size must not exceed 5MB.")

    ext = os.path.splitext(file.name)[1].lower().lstrip(".")
    signatures = DOCUMENT_SIGNATURES.get(ext)
    if not signatures:
        raise ValidationError("Only PDF, DOC, and DOCX files are allowed.")

    position = file.tell() if hasattr(file, "tell") else 0
    file.seek(0)
    head = file.read(8)
    file.seek(position)

    if not any(head.startswith(sig) for sig in signatures):
        raise ValidationError("The file content does not match its extension.")


def validate_image_size(file):
    if file.size > MAX_IMAGE_SIZE:
        raise ValidationError("Image size must not exceed 2MB.")
