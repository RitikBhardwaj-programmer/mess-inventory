"""Which ledger rows a user can see, where they can make an entry, and what they can correct.

Which role reaches an endpoint at all is in the `permission_classes` of each view. The rules here
depend on the data: a row that the user cannot see gives 404, and a visible row that their role
cannot change gives 403.
"""

from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import PermissionDenied, ValidationError

from accounts.models import User
from accounts.permissions import limit_to_own_mess
from catalog.models import Mess
from stock.models import StockMovement

Type = StockMovement.Type
Role = User.Role

# The two types that move stock between the store and a mess.
HANDOVER_TYPES = (Type.ISSUE, Type.RETURN)


def touches_store():
    """The rows that can change the store's stock: its own rows, issues, returns and the
    reversals of those."""
    return Q(mess__isnull=True) | Q(type__in=HANDOVER_TYPES) | Q(reverses__type__in=HANDOVER_TYPES)


def visible_movements(user):
    """Admin: everything. Store Manager: rows that touch the store. Mess Manager: own mess."""
    movements = limit_to_own_mess(StockMovement.objects.all(), user)
    if user.role == Role.STORE_MANAGER:
        return movements.filter(touches_store())
    return movements


def entry_mess(user, data):
    """The location of a new entry: a mess, or None for the store.

    A Mess Manager always writes to their own mess and may leave `mess` out. A Store Manager
    always writes to the store. The Admin must say where, so that a forgotten field does not
    silently become a store entry.
    """
    if user.role == Role.MESS_MANAGER:
        mess_id = data.get("mess", user.mess_id)
        if mess_id is None:
            raise PermissionDenied("A Mess Manager cannot change the store's stock.")
        return get_object_or_404(limit_to_own_mess(Mess.objects.all(), user, "pk"), pk=mess_id)

    if user.role == Role.STORE_MANAGER:
        if data.get("mess") is not None:
            raise PermissionDenied("A Store Manager cannot change a mess's stock.")
        return None

    if "mess" not in data:
        raise ValidationError({"mess": ["Send the mess, or null for the store."]})
    if data["mess"] is None:
        return None
    mess = Mess.objects.filter(pk=data["mess"]).first()
    if mess is None:
        raise ValidationError({"mess": ["This mess does not exist."]})
    return mess


def may_correct(user, movement):
    """For a movement from `visible_movements(user)`.

    Only the Admin can correct an accepted issue or return: both sides have confirmed it, so one
    side alone cannot undo it. The same holds for the rows of a resolved dispute.
    """
    if user.role == Role.ADMIN:
        return True
    if user.role == Role.STORE_MANAGER:
        return movement.mess_id is None and movement.disputed_issue_id is None
    return movement.type in (Type.CONSUME, Type.WASTE)
