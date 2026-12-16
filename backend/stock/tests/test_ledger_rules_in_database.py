"""The database refuses a wrong ledger row even if the code skips the service."""

from datetime import date
from uuid import uuid4

import pytest
from django.db import IntegrityError, connection, transaction

from stock.models import MovementEvent, StockMovement, StockRequest

pytestmark = pytest.mark.django_db


@pytest.fixture
def add(store_manager, rice):
    request = StockRequest.objects.create(
        request_id=uuid4(), action="TEST", payload={}, created_by=store_manager
    )

    def create(**fields):
        defaults = {
            "request": request,
            "created_by": store_manager,
            "item": rice,
            "quantity": 10,
            "date": date(2026, 12, 1),
        }
        return StockMovement.objects.create(**{**defaults, **fields})

    return create


def refused(call, *args, **kwargs):
    with pytest.raises(IntegrityError) as caught, transaction.atomic():
        call(*args, **kwargs)
    return str(caught.value)


def test_valid_rows_are_accepted(add, vendor, mess_a):
    receipt = add(type="RECEIPT", vendor=vendor, invoice_no="1")
    issue = add(type="ISSUE", mess=mess_a, status="PENDING")
    add(type="RETURN", mess=mess_a, status="PENDING")
    add(type="CONSUME", mess=mess_a)
    add(type="WASTE", reason="rats")
    add(type="WASTE", reason="lost in transit", disputed_issue=issue)
    add(type="ISSUE", mess=mess_a, status="ACCEPTED", disputed_issue=issue)
    add(type="ADJUST", mess=mess_a, direction="INCREASE", reason="count")
    add(type="REVERSAL", reverses=receipt, reason="mistake")


def test_wrong_rows_are_refused(add, vendor, mess_a):
    issue = add(type="ISSUE", mess=mess_a, status="PENDING")
    wrong = {
        "stock_movement_quantity_positive": {"type": "CONSUME", "mess": mess_a, "quantity": 0},
        "stock_movement_location_matches_type": {"type": "CONSUME"},
        "stock_movement_status_matches_type": {"type": "RECEIPT", "vendor": vendor, "status": "X"},
        "stock_movement_direction_matches_type": {"type": "ADJUST", "reason": "count"},
        "stock_movement_vendor_matches_type": {"type": "RECEIPT"},
        "stock_movement_reason_required": {"type": "WASTE"},
        "stock_movement_reverses_matches_type": {"type": "REVERSAL", "reason": "mistake"},
        "stock_movement_disputed_issue_matches_type": {
            "type": "CONSUME",
            "mess": mess_a,
            "disputed_issue": issue,
        },
    }
    names = {constraint.name for constraint in StockMovement._meta.constraints}
    # An unknown type breaks several constraints; PostgreSQL names only the first one.
    assert set(wrong) == names - {"stock_movement_type_valid"}
    assert "check constraint" in refused(add, type="GIFT")

    for constraint, fields in wrong.items():
        assert constraint in refused(add, **fields)


@pytest.mark.parametrize(
    "fields",
    [
        {"type": "RECEIPT", "mess": True, "vendor": True},
        {"type": "ISSUE", "status": "PENDING"},
        {"type": "ISSUE", "mess": True},
        {"type": "CONSUME", "mess": True, "quantity": -1},
        {"type": "CONSUME", "mess": True, "direction": "INCREASE"},
        {"type": "CONSUME", "mess": True, "vendor": True},
        {"type": "CONSUME", "mess": True, "invoice_no": "1"},
        {"type": "CONSUME", "mess": True, "status": "PENDING"},
    ],
)
def test_more_wrong_rows_are_refused(add, vendor, mess_a, fields):
    for name, value in (("mess", mess_a), ("vendor", vendor)):
        if name in fields:
            fields = {**fields, name: value}

    refused(add, **fields)


def test_a_row_cannot_be_deleted_or_edited(add, vendor, dal, mess_a, admin_user):
    row = add(type="RECEIPT", vendor=vendor)
    rows = StockMovement.objects.filter(pk=row.pk)

    changes = {
        "quantity": 11,
        "item": dal,
        "date": date(2026, 12, 2),
        "type": "WASTE",
        "mess": mess_a,
        "created_by": admin_user,
        "note": "changed",
        "invoice_no": "2",
    }
    for field, value in changes.items():
        assert "Only the status" in refused(rows.update, **{field: value})
    # `_raw_delete` skips Django's own checks.
    assert "cannot be deleted" in refused(lambda: rows._raw_delete(connection.alias))


@pytest.mark.parametrize(
    ("steps", "allowed"),
    [
        (["ACCEPTED"], True),
        (["CANCELLED"], True),
        (["DISPUTED", "ACCEPTED"], True),
        (["DISPUTED", "CANCELLED"], True),
        (["DISPUTED", "PENDING"], False),
        (["ACCEPTED", "CANCELLED"], False),
        (["ACCEPTED", "DISPUTED"], False),
        (["CANCELLED", "ACCEPTED"], False),
        (["CANCELLED", "PENDING"], False),
    ],
)
def test_status_steps(add, mess_a, steps, allowed):
    row = add(type="ISSUE", mess=mess_a, status="PENDING")
    rows = StockMovement.objects.filter(pk=row.pk)
    for status in steps[:-1]:
        rows.update(status=status)

    if allowed:
        rows.update(status=steps[-1])
    else:
        assert "cannot go from" in refused(rows.update, status=steps[-1])


def test_an_issue_starts_as_pending(add, mess_a):
    for type_ in ("ISSUE", "RETURN"):
        assert "starts as pending" in refused(add, type=type_, mess=mess_a, status="ACCEPTED")


@pytest.fixture
def new_request(store_manager):
    return lambda: StockRequest.objects.create(
        request_id=uuid4(), action="TEST", payload={}, created_by=store_manager
    )


@pytest.fixture
def add_reversed(add, new_request, mess_a):
    """add_reversed("ISSUE") adds an accepted issue and its reversal. Returns the request of the
    reversal, to which a correction adds the replacement."""

    def create(type_):
        row = add(type=type_, mess=mess_a, status="PENDING")
        StockMovement.objects.filter(pk=row.pk).update(status="ACCEPTED")
        request = new_request()
        add(request=request, type="REVERSAL", reverses=row, mess=mess_a, reason="mistake")
        return request

    return create


@pytest.mark.parametrize("type_", ["ISSUE", "RETURN"])
def test_the_replacement_of_an_accepted_row_can_start_as_accepted_once(
    add, add_reversed, new_request, mess_a, type_
):
    request = add_reversed(type_)
    row = {"type": type_, "mess": mess_a, "status": "ACCEPTED", "quantity": 9}

    # The matching reversal exists, but it belongs to another request.
    assert "starts as pending" in refused(add, request=new_request(), **row)
    add(request=request, **{**row, "date": date(2026, 12, 2)})
    assert "starts as pending" in refused(add, request=request, **row)


@pytest.mark.parametrize("wrong", ["item", "mess", "type", "status"])
def test_an_accepted_replacement_must_match_the_reversed_row(
    add, add_reversed, mess_a, mess_b, dal, wrong
):
    row = {"type": "ISSUE", "mess": mess_a, "status": "ACCEPTED"}
    value = {"item": dal, "mess": mess_b, "type": "RETURN", "status": "DISPUTED"}[wrong]

    assert "starts as pending" in refused(
        add, request=add_reversed("ISSUE"), **{**row, wrong: value}
    )


def test_the_reversal_of_another_kind_of_row_allows_nothing(add, new_request, mess_a):
    eaten = add(type="CONSUME", mess=mess_a)
    request = new_request()
    add(request=request, type="REVERSAL", reverses=eaten, mess=mess_a, reason="mistake")

    for type_ in ("ISSUE", "RETURN"):
        assert "starts as pending" in refused(
            add, request=request, type=type_, mess=mess_a, status="ACCEPTED"
        )


def test_a_reversal_must_match_its_row(add, vendor, dal, mess_a):
    receipt = add(type="RECEIPT", vendor=vendor)
    reversal = {"type": "REVERSAL", "reverses": receipt, "reason": "mistake"}

    for wrong in (
        {"quantity": 9},
        {"item": dal},
        {"mess": mess_a},
        {"date": date(2026, 12, 2)},
    ):
        assert "must match" in refused(add, **reversal, **wrong)

    first = add(**reversal)
    assert "reverses_id" in refused(add, **reversal)  # Only once.
    assert "must match" in refused(add, type="REVERSAL", reverses=first, reason="again")


@pytest.mark.parametrize("status", ["PENDING", "DISPUTED", "CANCELLED"])
def test_a_handover_that_is_not_accepted_cannot_be_reversed(add, mess_a, status):
    issue = add(type="ISSUE", mess=mess_a, status="PENDING")
    if status != "PENDING":
        StockMovement.objects.filter(pk=issue.pk).update(status=status)

    assert "must match" in refused(add, type="REVERSAL", reverses=issue, mess=mess_a, reason="x")


def test_events_and_requests_never_change(add, mess_a, store_manager):
    issue = add(type="ISSUE", mess=mess_a, status="PENDING")
    MovementEvent.objects.create(
        movement=issue, actor=store_manager, from_status="PENDING", to_status="CANCELLED"
    )

    assert "never change" in refused(MovementEvent.objects.update, note="x")
    assert "never change" in refused(
        lambda: MovementEvent.objects.all()._raw_delete(connection.alias)
    )
    assert "never change" in refused(StockRequest.objects.update, action="x")
