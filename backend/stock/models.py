"""The stock ledger. Only `stock/services.py` writes these tables.

Rows are added, never edited or deleted. The one column that changes is the `status` of an issue
or a return. The constraints below and the trigger of migrations 0002 and 0003 hold this for
code that skips the service, too.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q


class StockRequest(models.Model):
    """One save by a user. Its UUID comes from the client, so a double click saves only once."""

    request_id = models.UUIDField()
    action = models.CharField(max_length=20)
    # What the client sent: the same UUID with other content is a mistake, not a repeat.
    payload = models.JSONField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="stock_requests"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["request_id"], name="stock_request_id_unique"),
        ]

    def __str__(self):
        return f"{self.action} {self.request_id}"


class StockMovement(models.Model):
    """One ledger row.

    `mess` is the location: empty means the store. An issue and a return touch two locations,
    the store and `mess`. What a row does to a balance is defined in `services.effect_on()`.
    """

    class Type(models.TextChoices):
        RECEIPT = "RECEIPT", "Receipt"
        ISSUE = "ISSUE", "Issue"
        RETURN = "RETURN", "Return"
        CONSUME = "CONSUME", "Consumption"
        WASTE = "WASTE", "Wastage"
        ADJUST = "ADJUST", "Adjustment"
        REVERSAL = "REVERSAL", "Reversal"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        DISPUTED = "DISPUTED", "Disputed"
        CANCELLED = "CANCELLED", "Cancelled"

    class Direction(models.TextChoices):
        INCREASE = "INCREASE", "Increase"
        DECREASE = "DECREASE", "Decrease"

    request = models.ForeignKey(StockRequest, on_delete=models.PROTECT, related_name="movements")
    type = models.CharField(max_length=10, choices=Type.choices)
    item = models.ForeignKey("catalog.Item", on_delete=models.PROTECT, related_name="movements")
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    mess = models.ForeignKey(
        "catalog.Mess",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="movements",
        help_text="Empty for the store.",
    )
    date = models.DateField(help_text="The business date, not the moment of the entry.")
    direction = models.CharField(
        max_length=10, choices=Direction.choices, blank=True, help_text="Only for an adjustment."
    )
    status = models.CharField(
        max_length=10, choices=Status.choices, blank=True, help_text="Only for issue and return."
    )
    vendor = models.ForeignKey(
        "catalog.Vendor",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="movements",
        help_text="Only for a receipt.",
    )
    invoice_no = models.CharField(max_length=50, blank=True, help_text="Only for a receipt.")
    reason = models.CharField(max_length=200, blank=True)
    note = models.CharField(max_length=500, blank=True)
    # One-to-one: a row can be reversed once.
    reverses = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversal"
    )
    disputed_issue = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="loss_rows",
        help_text='Set on the reissue and the wastage row of "Resolve as loss".',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="stock_movements"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    type__in=[
                        "RECEIPT",
                        "ISSUE",
                        "RETURN",
                        "CONSUME",
                        "WASTE",
                        "ADJUST",
                        "REVERSAL",
                    ]
                ),
                name="stock_movement_type_valid",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gt=0), name="stock_movement_quantity_positive"
            ),
            models.CheckConstraint(
                condition=(
                    Q(type="RECEIPT", mess__isnull=True)
                    | Q(type__in=["ISSUE", "RETURN", "CONSUME"], mess__isnull=False)
                    | Q(type__in=["WASTE", "ADJUST", "REVERSAL"])
                ),
                name="stock_movement_location_matches_type",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        type__in=["ISSUE", "RETURN"],
                        status__in=["PENDING", "ACCEPTED", "DISPUTED", "CANCELLED"],
                    )
                    | (~Q(type__in=["ISSUE", "RETURN"]) & Q(status=""))
                ),
                name="stock_movement_status_matches_type",
            ),
            models.CheckConstraint(
                condition=(
                    Q(type="ADJUST", direction__in=["INCREASE", "DECREASE"])
                    | (~Q(type="ADJUST") & Q(direction=""))
                ),
                name="stock_movement_direction_matches_type",
            ),
            models.CheckConstraint(
                condition=(
                    Q(type="RECEIPT", vendor__isnull=False)
                    | (~Q(type="RECEIPT") & Q(vendor__isnull=True, invoice_no=""))
                ),
                name="stock_movement_vendor_matches_type",
            ),
            models.CheckConstraint(
                condition=~Q(type__in=["WASTE", "ADJUST", "REVERSAL"]) | ~Q(reason=""),
                name="stock_movement_reason_required",
            ),
            models.CheckConstraint(
                condition=(
                    Q(type="REVERSAL", reverses__isnull=False)
                    | (~Q(type="REVERSAL") & Q(reverses__isnull=True))
                ),
                name="stock_movement_reverses_matches_type",
            ),
            models.CheckConstraint(
                condition=(
                    Q(disputed_issue__isnull=True)
                    | Q(type="ISSUE")
                    | Q(type="WASTE", mess__isnull=True)
                ),
                name="stock_movement_disputed_issue_matches_type",
            ),
        ]

    def __str__(self):
        return f"{self.type} #{self.pk}"


class MovementEvent(models.Model):
    """Who changed the status of a movement, when, and the note they left."""

    movement = models.ForeignKey(StockMovement, on_delete=models.PROTECT, related_name="events")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="movement_events"
    )
    # Empty for a row that starts as accepted: the reissue of "Resolve as loss", and the Admin's
    # correction of an accepted issue or return.
    from_status = models.CharField(max_length=10, choices=StockMovement.Status.choices, blank=True)
    to_status = models.CharField(max_length=10, choices=StockMovement.Status.choices)
    note = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"#{self.movement_id}: {self.from_status} -> {self.to_status}"


class ReceiptBill(models.Model):
    """The vendor's bill or challan of one receipt save, as a PDF, JPEG or PNG.

    The bytes live in the database: the hosting has no lasting disk, and a bill is small. One
    bill per save; like the ledger, it is never changed or deleted (trigger of migration 0004).
    """

    MAX_SIZE = 2 * 1024 * 1024

    request = models.OneToOneField(StockRequest, on_delete=models.PROTECT, related_name="bill")
    filename = models.CharField(max_length=150)
    content_type = models.CharField(max_length=50)
    size = models.PositiveIntegerField()
    data = models.BinaryField()
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="receipt_bills"
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Bill {self.filename} of {self.request}"
