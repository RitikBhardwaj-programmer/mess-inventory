"""Catalog master data models and audit event log."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower


def clean_name(value):
    """Strip outer whitespace and collapse inner whitespace runs to a single space."""
    return " ".join(value.split())


class Unit(models.Model):
    """Measurement unit for items. Uniqueness is enforced via `UnitKey`."""

    code = models.CharField(max_length=50)
    name = models.CharField(max_length=100)
    allows_decimal = models.BooleanField(default=False)

    class Meta:
        ordering = ["code", "pk"]

    def __str__(self):
        return self.code

    def save(self, *args, **kwargs):
        self.code = clean_name(self.code)
        self.name = clean_name(self.name)
        super().save(*args, **kwargs)


class UnitKey(models.Model):
    """Normalised keys for a unit's code and name to enforce race-safe uniqueness."""

    key = models.CharField(max_length=100, unique=True)
    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name="keys")

    def __str__(self):
        return f"{self.key} -> {self.unit_id}"


class Category(models.Model):
    """Item category (e.g. Grains, Pulses)."""

    name = models.CharField(max_length=100)

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="catalog_category_name_ci_unique"),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = clean_name(self.name)
        super().save(*args, **kwargs)


class Item(models.Model):
    """A stockable food or supply item."""

    name = models.CharField(max_length=150)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="items")
    reorder_level = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="catalog_item_name_ci_unique"),
            models.CheckConstraint(
                condition=Q(reorder_level__isnull=True) | Q(reorder_level__gte=0),
                name="catalog_item_reorder_level_non_negative",
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = clean_name(self.name)
        super().save(*args, **kwargs)


class Mess(models.Model):
    """A hostel mess."""

    name = models.CharField(max_length=100)
    hostel_name = models.CharField(max_length=100)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "messes"
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="catalog_mess_name_ci_unique"),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = clean_name(self.name)
        self.hostel_name = clean_name(self.hostel_name)
        super().save(*args, **kwargs)


class Vendor(models.Model):
    """A supplier for central store receipts."""

    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(Lower("name"), name="catalog_vendor_name_ci_unique"),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = clean_name(self.name)
        self.phone = self.phone.strip()
        super().save(*args, **kwargs)


class CatalogEvent(models.Model):
    """Audit log entry written in the same transaction as every catalog API write."""

    class Action(models.TextChoices):
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="catalog_events",
    )
    action = models.CharField(max_length=10, choices=Action.choices)
    model_name = models.CharField(max_length=50)
    object_id = models.PositiveBigIntegerField()
    object_label = models.CharField(max_length=200)
    changes = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(action__in=["CREATE", "UPDATE", "DELETE"]),
                name="catalog_event_action_valid",
            ),
        ]

    def __str__(self):
        return f"{self.action} {self.model_name} #{self.object_id}"
