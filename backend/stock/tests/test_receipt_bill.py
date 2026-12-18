"""The vendor's bill or challan of a receipt (teachers' review, 2026-12).

Optional, uploaded by the Store Manager after the save, stored in the database. PDF, JPG or PNG
up to 2 MB, found from the first bytes. One bill per save; never replaced. The Admin and the
Store Manager download it.
"""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, IntegrityError, transaction

from accounts.models import User
from accounts.tests.helpers import client_for, make_user
from stock import bills
from stock.models import ReceiptBill, StockMovement
from stock.tests.helpers import MOVEMENTS, STOCK, correction, post, save

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


def _url(movement_id):
    return f"{STOCK}movements/{movement_id}/bill/"


def _file(data, name="bill.pdf", content_type="application/pdf"):
    return SimpleUploadedFile(name, data, content_type=content_type)


def _upload(client, movement_id, data=PDF, name="bill.pdf", content_type="application/pdf"):
    return client.post(
        _url(movement_id), {"file": _file(data, name, content_type)}, format="multipart"
    )


@pytest.fixture
def receipt(receive, rice, dal):
    """Two rows of one save: the bill belongs to the save, so to both rows."""
    return receive({rice: 10, dal: 5})


def test_store_manager_attaches_a_pdf_and_both_roles_download_it(receipt, store, admin):
    first, second = receipt
    assert first["has_bill"] is False

    response = _upload(store, first["id"], name="Sharma bill 12.PDF")
    assert response.status_code == 201
    assert response.json() == {
        "filename": "Sharma bill 12.pdf",
        "content_type": "application/pdf",
        "size": len(PDF),
    }

    for client in (store, admin):
        download = client.get(_url(second["id"]))
        assert download.status_code == 200
        assert download.content == PDF
        assert download["Content-Type"] == "application/pdf"
        assert download["Content-Disposition"] == 'attachment; filename="Sharma bill 12.pdf"'
        assert download["X-Content-Type-Options"] == "nosniff"
        assert download["Cache-Control"] == "no-store"

    detail = admin.get(f"{STOCK}movements/{second['id']}/").json()
    assert detail["has_bill"] is True
    listed = store.get(f"{STOCK}movements/", {"type": "RECEIPT"}).json()["results"]
    assert {row["has_bill"] for row in listed} == {True}


@pytest.mark.parametrize(
    ("data", "name", "content_type"),
    [(PNG, "challan.png", "image/png"), (JPEG, "challan.jpeg", "image/jpeg")],
)
def test_images_are_accepted(receipt, store, data, name, content_type):
    response = _upload(store, receipt[0]["id"], data, name, content_type)
    assert response.status_code == 201
    assert response.json()["content_type"] == content_type


def test_the_type_comes_from_the_bytes_not_the_name(receipt, store):
    # An HTML page called .pdf is refused...
    html = b"<html><script>alert(1)</script></html>"
    response = _upload(store, receipt[0]["id"], html, "bill.pdf", "application/pdf")
    assert response.status_code == 400
    assert response.json() == {"file": ["Only PDF, JPG and PNG files are accepted."]}

    # ...and a real PDF called .html is saved as a PDF.
    response = _upload(store, receipt[0]["id"], PDF, "../../evil<x>.html", "text/html")
    assert response.status_code == 201
    assert response.json()["filename"] == "evilx.pdf"
    assert response.json()["content_type"] == "application/pdf"


def test_size_and_empty_and_missing_file(receipt, store):
    big = PDF + b"0" * ReceiptBill.MAX_SIZE
    response = _upload(store, receipt[0]["id"], big)
    assert response.status_code == 400
    assert response.json() == {"file": ["The file is larger than 2 MB."]}

    exactly = PDF + b"0" * (ReceiptBill.MAX_SIZE - len(PDF))
    assert _upload(store, receipt[1]["id"], b"").status_code == 400
    missing = store.post(_url(receipt[0]["id"]), {}, format="multipart")
    assert missing.status_code == 400
    assert missing.json() == {"file": ["Choose a PDF, JPG or PNG file."]}
    assert _upload(store, receipt[0]["id"], exactly).status_code == 201


def test_a_body_far_above_the_limit_is_refused_before_it_is_read(receipt, store, monkeypatch):
    def never(upload):
        raise AssertionError("The body was read.")

    monkeypatch.setattr(bills, "read_upload", never)
    big = PDF + b"0" * (ReceiptBill.MAX_SIZE + 128 * 1024)
    response = _upload(store, receipt[0]["id"], big)
    assert response.status_code == 400
    assert response.json() == {"file": ["The file is larger than 2 MB."]}
    assert not ReceiptBill.objects.exists()


def test_a_bill_is_never_replaced(receipt, store):
    assert _upload(store, receipt[0]["id"]).status_code == 201
    second = _upload(store, receipt[1]["id"], PNG, "other.png", "image/png")
    assert second.status_code == 409
    assert store.get(_url(receipt[0]["id"])).content == PDF

    bill = ReceiptBill.objects.get()
    with pytest.raises(DatabaseError), transaction.atomic():
        ReceiptBill.objects.filter(pk=bill.pk).update(filename="changed.pdf")
    with pytest.raises(DatabaseError), transaction.atomic():
        ReceiptBill.objects.filter(pk=bill.pk).delete()


def test_who_may_attach_and_download(receipt, api, admin, mess, store):
    url = _url(receipt[0]["id"])
    assert api.get(url).status_code == 401
    assert _upload(api, receipt[0]["id"]).status_code == 401
    assert _upload(admin, receipt[0]["id"]).status_code == 403
    assert _upload(mess, receipt[0]["id"]).status_code == 403
    assert mess.get(url).status_code == 403

    # No bill yet: 404 for those who may download.
    assert store.get(url).status_code == 404
    assert admin.get(url).status_code == 404


def test_the_bill_route_has_no_other_methods(receipt, admin, store, mess):
    url = _url(receipt[0]["id"])
    assert _upload(store, receipt[0]["id"]).status_code == 201
    for method in ("put", "patch", "delete"):
        assert getattr(store, method)(url).status_code == 405
        assert getattr(admin, method)(url).status_code == 405
        assert getattr(mess, method)(url).status_code == 403
    assert store.get(url).content == PDF


def test_only_receipt_rows_take_a_bill(stock_mess, store, rice):
    stock_mess({rice: 10})
    issue = StockMovement.objects.filter(type=StockMovement.Type.ISSUE).first()
    assert _upload(store, issue.pk).status_code == 404
    assert store.get(_url(issue.pk)).status_code == 404
    assert _upload(store, 999999).status_code == 404


def test_other_rows_say_has_bill_false(stock_mess, mess, rice):
    stock_mess({rice: 10})
    saved = save(mess, f"{STOCK}consumption/", {rice: 1})
    assert saved[0]["has_bill"] is False
    assert saved[0]["takes_bill"] is False


def test_a_correction_row_takes_no_bill_of_its_own(receipt, store):
    """A correction is not a second delivery: its rows refuse a bill, and the bill of the
    delivery goes on the original receipt, before or after the correction."""
    assert receipt[0]["takes_bill"] is True
    body = correction(replacement={"quantity": "12"})
    response = post(store, f"{MOVEMENTS}{receipt[0]['id']}/correct/", body, expect=201)
    reversal, new = response.json()["movements"]
    for row in (reversal, new):
        assert row["has_bill"] is False
        assert row["takes_bill"] is False
        assert _upload(store, row["id"]).status_code == 404
        assert store.get(_url(row["id"])).status_code == 404

    assert _upload(store, receipt[0]["id"]).status_code == 201
    assert store.get(f"{MOVEMENTS}{new['id']}/").json()["has_bill"] is False
    assert ReceiptBill.objects.count() == 1


def test_a_lost_upload_race_is_409_not_500(receipt, store, monkeypatch):
    """Two uploads at once both pass the exists() check; the unique save decides."""

    def lose_the_race(**fields):
        raise IntegrityError("duplicate key value violates unique constraint")

    monkeypatch.setattr(ReceiptBill.objects, "create", lose_the_race)
    response = _upload(store, receipt[0]["id"])
    assert response.status_code == 409
    assert "already has a bill" in response.json()["detail"]


def test_a_temporary_password_reaches_no_bill(receipt, store):
    assert _upload(store, receipt[0]["id"]).status_code == 201
    # Only one active Store Manager may exist, so the downloader with a temporary password is
    # an Admin.
    temporary = client_for(make_user("tempadmin", role=User.Role.ADMIN, must_change_password=True))
    assert temporary.get(_url(receipt[0]["id"])).status_code == 403
    assert _upload(temporary, receipt[0]["id"]).status_code == 403
