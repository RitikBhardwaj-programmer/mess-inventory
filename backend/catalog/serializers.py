"""DRF serializers for catalog endpoints."""

from decimal import Decimal

from rest_framework import serializers

from accounts.models import User
from catalog.models import Category, Item, Mess, Unit, Vendor, clean_name
from catalog.units import normalise_unit
from config.fields import IdField


class _CleanedNameMixin:
    """Normalise `name` by stripping and collapsing whitespace, rejecting blank values."""

    def validate_name(self, value):
        cleaned = clean_name(value)
        if not cleaned:
            raise serializers.ValidationError("This field may not be blank.")
        return cleaned


class UnitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Unit
        fields = ["id", "code", "name", "allows_decimal"]

    def validate_code(self, value):
        cleaned = clean_name(value)
        if not normalise_unit(cleaned):
            raise serializers.ValidationError("Enter a valid unit code.")
        return cleaned

    def validate_name(self, value):
        cleaned = clean_name(value)
        if not normalise_unit(cleaned):
            raise serializers.ValidationError("Enter a valid unit name.")
        return cleaned


class CategorySerializer(_CleanedNameMixin, serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name"]


class ItemSerializer(_CleanedNameMixin, serializers.ModelSerializer):
    serializer_related_field = IdField

    category_name = serializers.CharField(source="category.name", read_only=True)
    unit_code = serializers.CharField(source="unit.code", read_only=True)
    allows_decimal = serializers.BooleanField(source="unit.allows_decimal", read_only=True)
    reorder_level = serializers.DecimalField(
        max_digits=12,
        decimal_places=3,
        required=False,
        allow_null=True,
        min_value=Decimal("0"),
    )

    class Meta:
        model = Item
        fields = [
            "id",
            "name",
            "category",
            "category_name",
            "unit",
            "unit_code",
            "allows_decimal",
            "reorder_level",
            "is_active",
        ]

    def validate_unit(self, value):
        # On a PATCH the item is locked (`update_object`), and every stock write locks it too, so
        # no movement can be saved between this check and the save.
        if (
            self.instance is not None
            and value != self.instance.unit
            and self.instance.movements.exists()
        ):
            raise serializers.ValidationError(
                "The unit cannot change, because this item already has stock movements."
            )
        return value


class MessSerializer(_CleanedNameMixin, serializers.ModelSerializer):
    class Meta:
        model = Mess
        fields = ["id", "name", "hostel_name", "is_active"]

    def validate_hostel_name(self, value):
        cleaned = clean_name(value)
        if not cleaned:
            raise serializers.ValidationError("This field may not be blank.")
        return cleaned

    def validate(self, attrs):
        if attrs.get("is_active") is False and self.instance is not None:
            has_active_manager = self.instance.managers.filter(
                role=User.Role.MESS_MANAGER, is_active=True
            ).exists()
            if has_active_manager:
                raise serializers.ValidationError(
                    {"is_active": ["Deactivate its Mess Manager first."]}
                )
        return attrs


class VendorSerializer(_CleanedNameMixin, serializers.ModelSerializer):
    phone = serializers.CharField(
        max_length=20, required=False, allow_blank=True, allow_null=True, default=""
    )

    class Meta:
        model = Vendor
        fields = ["id", "name", "phone", "is_active"]

    def validate_phone(self, value):
        return (value or "").strip()
