"""Which report data each role may see: the same rows as on their History page.

- Admin: everything.
- Mess Manager: their own mess only. A filter for another mess gives 404 (spec rule for another
  mess's data); the store's ledger gives 403.
- Store Manager: the rows that touch the store. Issues to every mess, and the item ledger and
  losses of the store. Consumption at a mess is not store data, so the consumption and
  issued-vs-consumed reports give 403.

`refuse_other_mess_ids()` runs before the filter serializer and `limit()` after it, so `limit()`
sees model instances, not raw ids.
"""

from rest_framework.exceptions import NotFound, PermissionDenied

from accounts.models import User
from stock.services import STORE

Role = User.Role

# Report name: how the location is named in its filters.
MESS_FILTER = "mess"  # Optional `mess`; empty means every mess.
LOCATION_FILTER = "location"  # `location`: STORE or a Mess (required for the item ledger).

STORE_MANAGER_REPORTS = {"issues", "item-ledger", "losses"}


def _own_mess(user):
    if user.mess_id is None:
        # A Mess Manager without a mess sees nothing (same as limit_to_own_mess).
        raise PermissionDenied("This account has no mess.")
    return user.mess


def refuse_other_mess_ids(user, query_params):
    """Before validation: a Mess Manager's request for any mess id but their own is 404, whether
    that mess exists or not. Otherwise 400 (no such mess) against 404 would tell which ids exist.
    """
    if user.role != Role.MESS_MANAGER:
        return
    for name in ("mess", "location"):
        value = str(query_params.get(name, "")).strip()
        if value and value.lower() != "store" and value != str(user.mess_id):
            raise NotFound()


def limit(user, report, filter_kind, params):
    """Return `params` cut down to what `user` may see, or raise 403 / 404."""
    if user.role == Role.ADMIN:
        return params

    if user.role == Role.MESS_MANAGER:
        own = _own_mess(user)
        if filter_kind == MESS_FILTER:
            asked = params.get("mess")
            if asked is not None and asked.pk != own.pk:
                raise NotFound()
            return {**params, "mess": own}
        asked = params.get("location")
        if asked == STORE:
            raise PermissionDenied("A Mess Manager sees the reports of their own mess only.")
        if asked is not None and asked.pk != own.pk:
            raise NotFound()
        return {**params, "location": own}

    if user.role == Role.STORE_MANAGER:
        if report not in STORE_MANAGER_REPORTS:
            raise PermissionDenied("The Store Manager does not see consumption at the messes.")
        if filter_kind == LOCATION_FILTER:
            asked = params.get("location")
            if asked is not None and asked != STORE:
                raise PermissionDenied("The Store Manager sees the store's ledger and losses only.")
            return {**params, "location": STORE}
        return params

    raise PermissionDenied()
