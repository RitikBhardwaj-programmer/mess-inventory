"""Query parameter validation for the report endpoints."""

from rest_framework import serializers

from catalog.models import Category, Item, Mess
from config.fields import IdField
from stock.services import STORE

MAX_RANGE_DAYS = 366


class LocationField(serializers.Field):
    """Either 'store' or the id of a mess (using IdField)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._mess_field = IdField(queryset=Mess.objects.all())

    def to_internal_value(self, data):
        if isinstance(data, str) and data.lower() == "store":
            return STORE
        return self._mess_field.to_internal_value(data)


class _BaseReportFilterSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    export = serializers.ChoiceField(choices=["csv", "xlsx", "pdf"], required=False)

    def validate(self, attrs):
        date_from = attrs["date_from"]
        date_to = attrs["date_to"]
        if date_from > date_to:
            raise serializers.ValidationError(
                {"date_from": ["Start date cannot be after end date."]}
            )
        if (date_to - date_from).days > MAX_RANGE_DAYS:
            raise serializers.ValidationError(
                {"date_to": [f"Date range cannot exceed {MAX_RANGE_DAYS} days."]}
            )
        return attrs


class MessItemCategoryFilterSerializer(_BaseReportFilterSerializer):
    mess = IdField(queryset=Mess.objects.all(), required=False)
    item = IdField(queryset=Item.objects.select_related("unit"), required=False)
    category = IdField(queryset=Category.objects.all(), required=False)


class ItemLedgerFilterSerializer(_BaseReportFilterSerializer):
    item = IdField(queryset=Item.objects.select_related("unit"))
    location = LocationField()


class LossesFilterSerializer(_BaseReportFilterSerializer):
    location = LocationField(required=False)
    item = IdField(queryset=Item.objects.select_related("unit"), required=False)
    category = IdField(queryset=Category.objects.all(), required=False)
