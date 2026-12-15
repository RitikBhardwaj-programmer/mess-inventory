from django.db import migrations

DEFAULT_UNITS = [
    ("kg", "Kilogram", True, ["kg"]),
    ("g", "Gram", True, ["g"]),
    ("L", "Litre", True, ["l"]),
    ("mL", "Millilitre", True, ["ml"]),
    ("pcs", "Pieces", False, ["pcs"]),
    ("dozen", "Dozen", False, ["dozen"]),
    ("packet", "Packet", False, ["packet"]),
]

DEFAULT_CATEGORIES = [
    "Grains",
    "Pulses",
    "Dairy",
    "Vegetables",
    "Fruits",
    "Spices",
    "Oil",
    "Other",
]


def load_defaults(apps, schema_editor):
    Unit = apps.get_model("catalog", "Unit")
    UnitKey = apps.get_model("catalog", "UnitKey")
    Category = apps.get_model("catalog", "Category")

    for code, name, allows_decimal, keys in DEFAULT_UNITS:
        if UnitKey.objects.filter(key__in=keys).exists():
            continue
        unit = Unit.objects.create(code=code, name=name, allows_decimal=allows_decimal)
        for key in keys:
            UnitKey.objects.create(key=key, unit=unit)

    for name in DEFAULT_CATEGORIES:
        if not Category.objects.filter(name__iexact=name).exists():
            Category.objects.create(name=name)


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0002_catalog_models"),
    ]

    operations = [
        migrations.RunPython(load_defaults, migrations.RunPython.noop),
    ]
