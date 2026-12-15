"""Role permissions and the per-mess data rule, shared by every app.

Spec rule: a role without access to an action gets 403 (a permission class below); another
mess's data gives 404 (`limit_to_own_mess` in the view's `get_queryset()`).

The permission classes check `User.role`, never Django's `is_staff`/`is_superuser`. Each one
matches exactly one role. Combine them for shared access, for example
`permission_classes = [IsStoreManager | IsAdminRole]`.
"""

from rest_framework.permissions import BasePermission

from accounts.models import User


class _HasRole(BasePermission):
    role = None

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.role == self.role)


class IsAdminRole(_HasRole):
    role = User.Role.ADMIN


class IsStoreManager(_HasRole):
    role = User.Role.STORE_MANAGER


class IsMessManager(_HasRole):
    role = User.Role.MESS_MANAGER


def limit_to_own_mess(queryset, user, mess_field="mess"):
    """Cut a queryset down to the rows of the user's own mess, if the user is a Mess Manager.

    `mess_field` is the path from the model to the mess: "mess", "issue__mess", or "pk" for
    `Mess` itself. Admin and Store Manager get the queryset unchanged: whether their role may
    use the endpoint at all is the permission class's job (403). Anyone else gets nothing.

    Use it in the query that returns or locks the data, not in a check before that query: the
    data can move to another mess between the two.
    """
    if not user.is_authenticated:
        return queryset.none()
    if user.role in (User.Role.ADMIN, User.Role.STORE_MANAGER):
        return queryset
    # Without the mess_id test, a missing mess would match the store's rows (mess IS NULL).
    if user.role != User.Role.MESS_MANAGER or user.mess_id is None:
        return queryset.none()
    return queryset.filter(**{mess_field: user.mess_id})
