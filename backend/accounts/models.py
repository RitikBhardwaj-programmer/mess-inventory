from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


def validate_email_domain(email):
    """Exact match on the part after the last '@', ignoring case, and only ASCII characters.

    `x@sub.nitsri.ac.in` and `x@nitsri.ac.in.evil.com` are rejected: no suffix or prefix
    matching. PostgreSQL reads some other letters as ASCII ones when it ignores case (U+017F as
    S), so an address with such a letter would be a second account for one login. As a field
    validator it covers the API and `createsuperuser`.
    """
    _, at, domain = email.rpartition("@")
    if not at or domain.lower() != settings.ALLOWED_EMAIL_DOMAIN or not email.isascii():
        raise ValidationError(f"Use a college email address (@{settings.ALLOWED_EMAIL_DOMAIN}).")


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        """`role` has no default: without one the database refuses the row."""
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", User.Role.ADMIN)
        if not extra_fields["is_staff"] or not extra_fields["is_superuser"]:
            raise ValueError("A superuser needs is_staff=True and is_superuser=True.")
        if extra_fields["role"] != User.Role.ADMIN:
            raise ValueError("A superuser needs the Admin role.")
        return self._create_user(email, password, **extra_fields)

    def get_by_natural_key(self, email):
        """Login ignores letter case, matching the uniqueness rule below."""
        return self.get(email__iexact=email)


class User(AbstractUser):
    """Login is by email; there is no username. `role` drives permissions, not `is_staff`.

    Accounts are deactivated, never deleted, so the stock history keeps the old name. The
    constraints below hold the role rules of spec section 4 even for code that skips the API.
    """

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        STORE_MANAGER = "STORE_MANAGER", "Store Manager"
        MESS_MANAGER = "MESS_MANAGER", "Mess Manager"

    username = None
    email = models.EmailField("email address", unique=True, validators=[validate_email_domain])
    role = models.CharField(max_length=20, choices=Role.choices)
    mess = models.ForeignKey(
        "catalog.Mess",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="managers",
        help_text="Only for a Mess Manager.",
    )
    # Set with every temporary password. Until it is cleared, the API refuses everything
    # except the password change (accounts/auth.py).
    must_change_password = models.BooleanField(default=False)
    # Every token carries this number. Raising it ends all sessions of the user at once,
    # access tokens included (accounts/auth.py).
    session_version = models.PositiveIntegerField(default=0)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            # `unique=True` alone lets A@x.edu and a@x.edu both exist on PostgreSQL.
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
            models.CheckConstraint(
                condition=Q(role__in=["ADMIN", "STORE_MANAGER", "MESS_MANAGER"]),
                name="accounts_user_role_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(role="MESS_MANAGER", mess__isnull=False)
                    | (~Q(role="MESS_MANAGER") & Q(mess__isnull=True))
                ),
                name="accounts_user_mess_matches_role",
            ),
            models.UniqueConstraint(
                fields=["role"],
                condition=Q(role="STORE_MANAGER", is_active=True),
                name="accounts_user_one_active_store_manager",
            ),
            models.UniqueConstraint(
                fields=["mess"],
                condition=Q(role="MESS_MANAGER", is_active=True),
                name="accounts_user_one_active_manager_per_mess",
            ),
        ]

    def __str__(self):
        return self.email
