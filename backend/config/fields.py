"""Serializer fields shared by every app."""

from rest_framework.serializers import PrimaryKeyRelatedField


class IdField(PrimaryKeyRelatedField):
    """The id of a row, as an integer or a string of digits. Use it for every foreign key input.

    DRF's own field gives the value to int(): 3.9 becomes row 3, and 1e999, which JSON reads as
    infinity, becomes a server error.
    """

    def to_internal_value(self, data):
        is_integer = isinstance(data, int) and not isinstance(data, bool)
        is_digits = isinstance(data, str) and data.isascii() and data.isdigit()
        if not (is_integer or is_digits):
            self.fail("incorrect_type", data_type=type(data).__name__)
        return super().to_internal_value(data)
