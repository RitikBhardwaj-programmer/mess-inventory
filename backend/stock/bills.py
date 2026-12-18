"""Checks for an uploaded vendor bill or challan.

The type comes from the file's first bytes, not from its name or the browser's content type,
both of which the client chooses. The download is always an attachment with `nosniff`, so a
browser never runs a file as a page.
"""

import re

from django.db.models import BooleanField, Exists, ExpressionWrapper, OuterRef, Q
from rest_framework.exceptions import ValidationError

from stock.models import ReceiptBill, StockMovement

# First bytes of each accepted type: (content type, file extension).
SIGNATURES = [
    (b"%PDF-", ("application/pdf", ".pdf")),
    (b"\x89PNG\r\n\x1a\n", ("image/png", ".png")),
    (b"\xff\xd8\xff", ("image/jpeg", ".jpg")),
]

_UNSAFE = re.compile(r"[^A-Za-z0-9._ -]+")
BODY_MARGIN = 64 * 1024


def _error(message):
    return ValidationError({"file": [message]})


def check_body_size(request):
    """Refuse a body far above the limit before Django reads it.

    The multipart form adds a few hundred bytes around the file, so the margin is generous.
    """
    try:
        length = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    if length > ReceiptBill.MAX_SIZE + BODY_MARGIN:
        raise _error("The file is larger than 2 MB.")


def read_upload(upload):
    """Return (data, content_type, filename) of a valid upload, or raise a 400 on `file`."""
    if upload is None:
        raise _error("Choose a PDF, JPG or PNG file.")
    if upload.size > ReceiptBill.MAX_SIZE:
        raise _error("The file is larger than 2 MB.")
    data = upload.read(ReceiptBill.MAX_SIZE + 1)
    if len(data) > ReceiptBill.MAX_SIZE:
        raise _error("The file is larger than 2 MB.")
    if not data:
        raise _error("The file is empty.")
    for magic, (content_type, extension) in SIGNATURES:
        if data.startswith(magic):
            return data, content_type, clean_filename(upload.name, extension)
    raise _error("Only PDF, JPG and PNG files are accepted.")


def clean_filename(name, extension):
    """A short, plain file name that ends in the extension of the type found."""
    stem = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    stem = stem.rsplit(".", 1)[0] if "." in stem else stem
    stem = _UNSAFE.sub("", stem).strip(" .")[:100] or "bill"
    return f"{stem}{extension}"


RECEIPT_ACTION = "RECEIPT"  # `StockRequest.action` of a vendor delivery (`services.receipt`).


def takes_bill(movements):
    """The receipt rows of a vendor delivery: the only rows a bill belongs to."""
    return movements.filter(type=StockMovement.Type.RECEIPT, request__action=RECEIPT_ACTION)


def with_has_bill(movements):
    """Add `has_bill` (the save of the row has a bill) and `takes_bill` (it may have one)."""
    bills = ReceiptBill.objects.filter(request_id=OuterRef("request_id"))
    receipt_of_a_delivery = Q(type=StockMovement.Type.RECEIPT, request__action=RECEIPT_ACTION)
    return movements.annotate(
        has_bill=Exists(bills),
        takes_bill=ExpressionWrapper(receipt_of_a_delivery, output_field=BooleanField()),
    )
