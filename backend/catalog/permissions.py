"""Catalog permission helpers built on the shared role classes in accounts."""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class ReadOnly(BasePermission):
    """Allow safe methods only; compose with role permissions using `&`."""

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS
