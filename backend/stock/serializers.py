"""Input and output of the stock endpoints.

The input serializers check only the shape of the data. Every rule that depends on the database
(stock, dates, active items, whole numbers) is checked in the service, on locked rows.
"""

from decimal import Decimal

from rest_framework import serializers

from catalog.models import Item, Mess, Vendor
from config.fields import IdField
from stock import bills
from stock.models import MovementEvent, ReceiptBill, StockMovement

MAX_ROWS = 200


def _quantity(**kwargs):
    kwargs.setdefault("min_value", Decimal("0.001"))
    return serializers.DecimalField(max_digits=12, decimal_places=3, **kwargs)


def _reason(**kwargs):
    return serializers.CharField(max_length=200, **kwargs)


def _optional_note():
    return serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


# --- Input: new entries ---


class RowSerializer(serializers.Serializer):
    item = IdField(queryset=Item.objects.all())
    quantity = _quantity()


class WastageRowSerializer(RowSerializer):
    reason = _reason()


class AdjustmentRowSerializer(WastageRowSerializer):
    direction = serializers.ChoiceField(choices=StockMovement.Direction.choices)


class _EntrySerializer(serializers.Serializer):
    request_id = serializers.UUIDField()
    date = serializers.DateField()
    note = _optional_note()


class ReceiptSerializer(_EntrySerializer):
    vendor = IdField(queryset=Vendor.objects.all())
    invoice_no = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    rows = RowSerializer(many=True, allow_empty=False, max_length=MAX_ROWS)


class IssueSerializer(_EntrySerializer):
    mess = IdField(queryset=Mess.objects.all())
    rows = RowSerializer(many=True, allow_empty=False, max_length=MAX_ROWS)


class MessEntrySerializer(_EntrySerializer):
    """A return or a consumption. `permissions.entry_mess()` turns `mess` into the location."""

    mess = serializers.IntegerField(required=False)
    rows = RowSerializer(many=True, allow_empty=False, max_length=MAX_ROWS)


class WastageSerializer(_EntrySerializer):
    mess = serializers.IntegerField(required=False, allow_null=True)
    rows = WastageRowSerializer(many=True, allow_empty=False, max_length=MAX_ROWS)


class AdjustmentSerializer(_EntrySerializer):
    mess = serializers.IntegerField(required=False, allow_null=True)
    rows = AdjustmentRowSerializer(many=True, allow_empty=False, max_length=MAX_ROWS)


# --- Input: actions on one movement ---


class OptionalNoteSerializer(serializers.Serializer):
    note = _optional_note()


class RequiredNoteSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=500)


class ResolveLossSerializer(RequiredNoteSerializer):
    request_id = serializers.UUIDField()
    # 0 = nothing arrived.
    received_quantity = _quantity(min_value=Decimal("0"))


class ReplacementSerializer(serializers.Serializer):
    """Only the fields that change; the others keep the value of the corrected row."""

    item = IdField(queryset=Item.objects.all(), required=False)
    quantity = _quantity(required=False)
    date = serializers.DateField(required=False)
    vendor = IdField(queryset=Vendor.objects.all(), required=False)
    invoice_no = serializers.CharField(max_length=50, required=False, allow_blank=True)
    mess = IdField(queryset=Mess.objects.all(), required=False)
    direction = serializers.ChoiceField(choices=StockMovement.Direction.choices, required=False)
    reason = _reason(required=False)

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError("Change at least one field, or send null.")
        return attrs


def sent_replacement_fields(data):
    """The fields in the `replacement` of an unchecked request body. Reads no value."""
    replacement = data.get("replacement") if isinstance(data, dict) else None
    if not isinstance(replacement, dict):
        return []
    return [name for name in ReplacementSerializer().fields if name in replacement]


class CorrectSerializer(serializers.Serializer):
    request_id = serializers.UUIDField()
    reason = _reason()
    note = _optional_note()
    # Required, so that a forgotten field does not silently remove the entry: null means
    # "reverse it and enter nothing new".
    replacement = ReplacementSerializer(allow_null=True)


# --- Output ---


def _display_name(user):
    """Never the email: a Mess Manager sees these names too."""
    return user.get_full_name() or user.get_role_display()


class EventSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = MovementEvent
        fields = ["from_status", "to_status", "note", "actor", "actor_name", "created_at"]

    def get_actor_name(self, event):
        return _display_name(event.actor)


class MovementSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source="item.name")
    unit_code = serializers.CharField(source="item.unit.code")
    mess_name = serializers.CharField(source="mess.name", default=None)
    vendor_name = serializers.CharField(source="vendor.name", default=None)
    created_by_name = serializers.SerializerMethodField()
    reversed_by = serializers.SerializerMethodField()
    has_bill = serializers.SerializerMethodField()
    takes_bill = serializers.SerializerMethodField()
    events = EventSerializer(many=True)

    class Meta:
        model = StockMovement
        fields = [
            "id",
            "type",
            "item",
            "item_name",
            "unit_code",
            "quantity",
            "direction",
            "mess",
            "mess_name",
            "date",
            "status",
            "vendor",
            "vendor_name",
            "invoice_no",
            "has_bill",
            "takes_bill",
            "reason",
            "note",
            "reverses",
            "reversed_by",
            "disputed_issue",
            "created_by",
            "created_by_name",
            "created_at",
            "events",
        ]
        read_only_fields = fields

    def get_created_by_name(self, movement):
        return _display_name(movement.created_by)

    def get_reversed_by(self, movement):
        reversal = getattr(movement, "reversal", None)
        return reversal.pk if reversal else None

    def get_has_bill(self, movement):
        """Lists annotate it (`bills.with_has_bill`); a single new row asks the database."""
        if movement.type != StockMovement.Type.RECEIPT:
            return False
        annotated = getattr(movement, "has_bill", None)
        if annotated is not None:
            return annotated
        return ReceiptBill.objects.filter(request_id=movement.request_id).exists()

    def get_takes_bill(self, movement):
        """A receipt row of a vendor delivery, not of a correction (`bills.takes_bill`)."""
        if movement.type != StockMovement.Type.RECEIPT:
            return False
        annotated = getattr(movement, "takes_bill", None)
        if annotated is not None:
            return annotated
        return movement.request.action == bills.RECEIPT_ACTION


class BalanceSerializer(serializers.ModelSerializer):
    """An item with `balance`, which the view sets."""

    item = serializers.IntegerField(source="pk")
    item_name = serializers.CharField(source="name")
    category_name = serializers.CharField(source="category.name")
    unit_code = serializers.CharField(source="unit.code")
    allows_decimal = serializers.BooleanField(source="unit.allows_decimal")
    balance = serializers.DecimalField(max_digits=None, decimal_places=3)

    class Meta:
        model = Item
        fields = [
            "item",
            "item_name",
            "category",
            "category_name",
            "unit_code",
            "allows_decimal",
            "is_active",
            "balance",
        ]
        read_only_fields = fields
