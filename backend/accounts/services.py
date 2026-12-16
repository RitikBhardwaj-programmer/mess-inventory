"""Changes to user accounts. Each one runs in a transaction with the needed rows locked.

Lock order: users (active Admins by id, then the changed user), then the mess. The order for stock
is in stock/services.py; stock writes lock no user.

Both locks are `no_key`. Almost every write stores who did it, and the foreign key check of that
row needs a key lock on the user at commit. A full lock on the Admins would block that check, and
with a lock on the mess in the other transaction the two would deadlock.
"""

import secrets
from contextlib import contextmanager

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError

from accounts.models import User
from catalog.models import Mess

LAST_ADMIN = "This is the last active Admin. Make another Admin first."
INACTIVE_MESS = "This mess is inactive. Activate the mess first."

# The database decides who wins when two requests arrive together; these are its answers in
# words. Keys are the constraint names in accounts/models.py.
CONSTRAINT_ERRORS = {
    "accounts_user_email_key": {"email": ["A user with this email already exists."]},
    "accounts_user_email_ci_unique": {"email": ["A user with this email already exists."]},
    "accounts_user_one_active_store_manager": {
        "role": ["There is already an active Store Manager. Deactivate that account first."]
    },
    "accounts_user_one_active_manager_per_mess": {
        "mess": ["This mess already has an active Mess Manager. Deactivate that account first."]
    },
}

# No 0/o, 1/l/i: the Admin may read the password out loud or write it on paper.
TEMPORARY_PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # noqa: S105


def make_temporary_password():
    """Four groups of four, e.g. `x7km-...`: 16 random characters, about 79 bits."""
    groups = [
        "".join(secrets.choice(TEMPORARY_PASSWORD_ALPHABET) for _ in range(4)) for _ in range(4)
    ]
    return "-".join(groups)


@contextmanager
def constraint_errors():
    """Turn a violated rule of CONSTRAINT_ERRORS into a 400. Use it outside `atomic()`."""
    try:
        yield
    except IntegrityError as exc:
        diagnostics = getattr(exc.__cause__, "diag", None)
        errors = CONSTRAINT_ERRORS.get(getattr(diagnostics, "constraint_name", None))
        if errors is None:
            raise
        raise ValidationError(errors) from exc


def lock_user(pk):
    """The user, locked and freshly read; 404 if there is none. Call it inside `atomic()`.

    All active Admins are locked first, always in the same order. So two requests that remove
    an Admin each run one after the other, and the second one sees the result of the first.
    """
    users = User.objects.select_for_update(no_key=True)
    list(users.filter(role=User.Role.ADMIN, is_active=True).order_by("pk"))
    return get_object_or_404(users, pk=pk)


def require_active_mess(mess):
    """Lock the mess that a Mess Manager gets, so that nobody switches it off meanwhile, and
    refuse it if it is inactive. None is allowed: the other roles have no mess."""
    if mess is None:
        return
    if not Mess.objects.select_for_update(no_key=True).get(pk=mess.pk).is_active:
        raise ValidationError({"mess": [INACTIVE_MESS]})


def is_last_active_admin(user):
    """Only reliable for a user from `lock_user`."""
    if user.role != User.Role.ADMIN or not user.is_active:
        return False
    others = User.objects.filter(role=User.Role.ADMIN, is_active=True).exclude(pk=user.pk)
    return not others.exists()


def set_password_and_end_sessions(user, password, *, temporary):
    """`user` must be locked. Every token issued before this stops working."""
    user.set_password(password)
    user.must_change_password = temporary
    user.session_version += 1
    user.save(update_fields=["password", "must_change_password", "session_version"])


def create_user(data):
    """Returns the new user and the temporary password, which is stored only as a hash."""
    password = make_temporary_password()
    with constraint_errors(), transaction.atomic():
        require_active_mess(data.get("mess"))
        user = User.objects.create_user(password=password, must_change_password=True, **data)
    return user, password


def reset_password(pk):
    password = make_temporary_password()
    with transaction.atomic():
        user = lock_user(pk)
        set_password_and_end_sessions(user, password, temporary=True)
    return user, password


def set_active(pk, active):
    with constraint_errors(), transaction.atomic():
        user = lock_user(pk)
        if not active and is_last_active_admin(user):
            raise ValidationError({"detail": LAST_ADMIN})
        if active:
            require_active_mess(user.mess)
        if user.is_active != active:
            user.is_active = active
            # Also raised here: otherwise a token from before a deactivation would work again
            # after a quick reactivation.
            user.session_version += 1
            user.save(update_fields=["is_active", "session_version"])
    return user
