"""Query filters of the stock read endpoints."""

import django_filters
from django import forms
from django_filters import rest_framework as filters

from catalog.models import Item
from stock.models import StockMovement


class IdFilter(django_filters.Filter):
    """An unknown id gives an empty list, so it does not show whether another mess exists."""

    field_class = forms.IntegerField


class MovementFilter(filters.FilterSet):
    # `type` and `status` can be repeated: ?status=PENDING&status=DISPUTED
    type = filters.MultipleChoiceFilter(choices=StockMovement.Type.choices)
    status = filters.MultipleChoiceFilter(choices=StockMovement.Status.choices)
    item = IdFilter()
    category = IdFilter(field_name="item__category")
    mess = IdFilter()
    vendor = IdFilter()
    date_from = filters.DateFilter(field_name="date", lookup_expr="gte")
    date_to = filters.DateFilter(field_name="date", lookup_expr="lte")

    class Meta:
        model = StockMovement
        fields = []


class BalanceFilter(filters.FilterSet):
    """`in_stock` is in the view, because the balance is not a column."""

    category = IdFilter()

    class Meta:
        model = Item
        fields = []
