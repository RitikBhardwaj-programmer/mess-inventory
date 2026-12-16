"""Seed a clean database with deterministic demo data for NIT Srinagar Mess Inventory."""

import os
import random
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models.functions import Lower

from accounts.models import User
from catalog.models import Category, Item, Mess, Unit, Vendor
from stock import services
from stock.models import StockMovement

DEMO_MESSES = [
    ("Demo Mess 1 (Jhelum)", "Jhelum Hostel"),
    ("Demo Mess 2 (Chenab)", "Chenab Hostel"),
    ("Demo Mess 3 (Ravi)", "Ravi Hostel"),
    ("Demo Mess 4 (Indus)", "Indus Hostel"),
    ("Demo Mess 5 (Lidder)", "Lidder Hostel"),
    ("Demo Mess 6 (Sindh)", "Sindh Hostel"),
    ("Demo Mess 7 (Tawi)", "Tawi Hostel"),
    ("Demo Mess 8 (Beas)", "Beas Hostel"),
    ("Demo Mess 9 (Sutlej)", "Sutlej Hostel"),
    ("Demo Mess 10 (Dal)", "Dal Hostel"),
]

DEMO_VENDORS = [
    ("Kashmir Valley Agro", "9419000001"),
    ("Srinagar Wholesale Mart", "9419000002"),
    ("Himalayan Dairy Co.", "9419000003"),
    ("Northern Spice & Oils", "9419000004"),
]

# (name, category_name, unit_code, reorder_level, initial_store_qty)
DEMO_ITEMS = [
    ("Basmati Rice", "Grains", "kg", Decimal("100.000"), Decimal("900.000")),
    ("Wheat Flour (Atta)", "Grains", "kg", Decimal("120.000"), Decimal("950.000")),
    ("Semolina (Suji)", "Grains", "kg", Decimal("25.000"), Decimal("180.000")),
    ("Flattened Rice (Poha)", "Grains", "kg", Decimal("20.000"), Decimal("150.000")),
    ("Toor Dal", "Pulses", "kg", Decimal("50.000"), Decimal("400.000")),
    ("Moong Dal", "Pulses", "kg", Decimal("40.000"), Decimal("320.000")),
    ("Rajma", "Pulses", "kg", Decimal("60.000"), Decimal("450.000")),
    ("Chana Dal", "Pulses", "kg", Decimal("40.000"), Decimal("300.000")),
    ("Fresh Milk", "Dairy", "L", Decimal("100.000"), Decimal("800.000")),
    ("Paneer", "Dairy", "kg", Decimal("20.000"), Decimal("40.000")),
    ("Curd", "Dairy", "kg", Decimal("30.000"), Decimal("240.000")),
    ("Butter", "Dairy", "packet", Decimal("30.000"), Decimal("250.000")),
    ("Potatoes", "Vegetables", "kg", Decimal("80.000"), Decimal("700.000")),
    ("Onions", "Vegetables", "kg", Decimal("80.000"), Decimal("650.000")),
    ("Tomatoes", "Vegetables", "kg", Decimal("40.000"), Decimal("380.000")),
    ("Green Peas", "Vegetables", "kg", Decimal("25.000"), Decimal("200.000")),
    ("Apples", "Fruits", "kg", Decimal("40.000"), Decimal("50.000")),
    ("Bananas", "Fruits", "dozen", Decimal("30.000"), Decimal("260.000")),
    ("Turmeric Powder", "Spices", "g", Decimal("2000.000"), Decimal("15000.000")),
    ("Red Chilli Powder", "Spices", "g", Decimal("2000.000"), Decimal("15000.000")),
    ("Cumin Seeds (Jeera)", "Spices", "g", Decimal("1500.000"), Decimal("12000.000")),
    ("Iodised Salt", "Spices", "packet", Decimal("40.000"), Decimal("300.000")),
    ("Mustard Oil", "Oil", "L", Decimal("60.000"), Decimal("420.000")),
    ("Refined Sunflower Oil", "Oil", "L", Decimal("60.000"), Decimal("400.000")),
    ("Eggs", "Other", "pcs", Decimal("300.000"), Decimal("2500.000")),
    ("Tea Leaves", "Other", "kg", Decimal("15.000"), Decimal("100.000")),
    ("Sugar", "Other", "kg", Decimal("60.000"), Decimal("420.000")),
    ("Rose Water", "Other", "mL", Decimal("500.000"), Decimal("4000.000")),
]


def _read_passwords():
    passwords = {}
    for env_name in ("DEMO_ADMIN_PASSWORD", "DEMO_STORE_PASSWORD", "DEMO_MESS_PASSWORD"):
        value = os.environ.get(env_name, "")
        if not value:
            raise CommandError(f"{env_name} must be set.")
        try:
            validate_password(value)
        except ValidationError as exc:
            raise CommandError(f"{env_name} is not valid: {' '.join(exc.messages)}") from exc
        passwords[env_name] = value
    return passwords


class Command(BaseCommand):
    help = "Populate an empty database with deterministic demo data (requires DEMO_DATA=true)."

    def handle(self, *args, **options):
        if os.environ.get("DEMO_DATA", "").strip().lower() != "true":
            raise CommandError("Set DEMO_DATA=true to run seed_demo.")

        if StockMovement.objects.exists():
            self.stdout.write("Demo data exists")
            return

        passwords = _read_passwords()
        domain = settings.ALLOWED_EMAIL_DOMAIN
        demo_emails = [
            f"demo.admin@{domain}",
            f"demo.store@{domain}",
            *[f"demo.mess{i}@{domain}" for i in range(1, 11)],
        ]

        with transaction.atomic():
            if StockMovement.objects.exists():
                self.stdout.write("Demo data exists")
                return

            if (
                User.objects.annotate(email_l=Lower("email"))
                .filter(email_l__in=demo_emails)
                .exists()
            ):
                raise CommandError("Demo user accounts already exist.")

            if User.objects.filter(role=User.Role.STORE_MANAGER, is_active=True).exists():
                raise CommandError("An active Store Manager already exists.")

            mess_names = [name.lower() for name, _ in DEMO_MESSES]
            if Mess.objects.annotate(name_l=Lower("name")).filter(name_l__in=mess_names).exists():
                raise CommandError("Demo messes already exist.")

            self._create_demo_data(passwords, domain)

        self.stdout.write(self.style.SUCCESS("Seeded demo data."))

    def _create_demo_data(self, passwords, domain):
        # Deterministic pseudo-random choices for demo quantities; not security-sensitive.
        rng = random.Random(1)  # noqa: S311

        messes = [
            Mess.objects.create(name=name, hostel_name=hostel) for name, hostel in DEMO_MESSES
        ]
        admin = User.objects.create_user(
            email=f"demo.admin@{domain}",
            password=passwords["DEMO_ADMIN_PASSWORD"],
            role=User.Role.ADMIN,
            first_name="Demo",
            last_name="Admin",
            must_change_password=False,
        )
        store = User.objects.create_user(
            email=f"demo.store@{domain}",
            password=passwords["DEMO_STORE_PASSWORD"],
            role=User.Role.STORE_MANAGER,
            first_name="Demo",
            last_name="Store Manager",
            must_change_password=False,
        )
        mess_managers = [
            User.objects.create_user(
                email=f"demo.mess{idx}@{domain}",
                password=passwords["DEMO_MESS_PASSWORD"],
                role=User.Role.MESS_MANAGER,
                mess=mess,
                first_name=f"Mess {idx}",
                last_name="Manager",
                must_change_password=False,
            )
            for idx, mess in enumerate(messes, start=1)
        ]

        vendors = [Vendor.objects.create(name=name, phone=phone) for name, phone in DEMO_VENDORS]
        categories = {c.name: c for c in Category.objects.all()}
        units = {u.code: u for u in Unit.objects.all()}

        items = {}
        for name, cat_name, unit_code, reorder_level, _ in DEMO_ITEMS:
            category = categories.get(cat_name) or Category.objects.create(name=cat_name)
            unit = units[unit_code]
            items[name] = Item.objects.create(
                name=name,
                category=category,
                unit=unit,
                reorder_level=reorder_level,
            )

        today = services.today()
        day = lambda offset: today - timedelta(days=offset)  # noqa: E731

        # 1. Initial store receipts 6 days ago (Admin back-dated with note).
        for vendor_idx, chunk in enumerate(
            [DEMO_ITEMS[:7], DEMO_ITEMS[7:14], DEMO_ITEMS[14:21], DEMO_ITEMS[21:]]
        ):
            services.receipt(
                admin,
                {
                    "request_id": uuid4(),
                    "date": day(6),
                    "vendor": vendors[vendor_idx],
                    "invoice_no": f"DEMO-INV-{101 + vendor_idx}",
                    "note": "Initial weekly store receipt (demo seed)",
                    "rows": [
                        {"item": items[name], "quantity": qty} for name, _, _, _, qty in chunk
                    ],
                },
            )

        # 2. Mid-week store receipt 2 days ago (Store Manager), keeping Paneer & Apples low-stock.
        services.receipt(
            store,
            {
                "request_id": uuid4(),
                "date": day(2),
                "vendor": vendors[0],
                "invoice_no": "DEMO-INV-205",
                "note": "Mid-week replenishment",
                "rows": [
                    {"item": items["Basmati Rice"], "quantity": Decimal("250.000")},
                    {"item": items["Fresh Milk"], "quantity": Decimal("200.000")},
                    {"item": items["Potatoes"], "quantity": Decimal("150.000")},
                ],
            },
        )

        # 3. Issue and accept stock across all 10 messes on day(6) so every mess starts stocked.
        staple_issues = [
            ("Basmati Rice", Decimal("45.000")),
            ("Wheat Flour (Atta)", Decimal("45.000")),
            ("Toor Dal", Decimal("18.000")),
            ("Moong Dal", Decimal("14.000")),
            ("Rajma", Decimal("18.000")),
            ("Fresh Milk", Decimal("35.000")),
            ("Curd", Decimal("10.000")),
            ("Potatoes", Decimal("30.000")),
            ("Onions", Decimal("25.000")),
            ("Tomatoes", Decimal("16.000")),
            ("Mustard Oil", Decimal("18.000")),
            ("Sugar", Decimal("18.000")),
            ("Eggs", Decimal("120")),
            ("Bananas", Decimal("12")),
        ]
        for mess, manager in zip(messes, mess_managers, strict=True):
            issued_rows, _ = services.issue(
                admin,
                {
                    "request_id": uuid4(),
                    "date": day(6),
                    "mess": mess,
                    "note": "Initial weekly issue to mess (demo seed)",
                    "rows": [{"item": items[name], "quantity": qty} for name, qty in staple_issues],
                },
            )
            visible_to_mess = StockMovement.objects.filter(mess=mess)
            for row in issued_rows:
                services.accept(manager, visible_to_mess, row.pk, "Received in full")

        # Drive Paneer (40 - 25 = 15 <= 20) and Apples (50 - 20 = 30 <= 40) to low stock.
        low_stock_issue, _ = services.issue(
            admin,
            {
                "request_id": uuid4(),
                "date": day(5),
                "mess": messes[0],
                "note": "Special menu issue (demo seed)",
                "rows": [
                    {"item": items["Paneer"], "quantity": Decimal("25.000")},
                    {"item": items["Apples"], "quantity": Decimal("20.000")},
                ],
            },
        )
        for row in low_stock_issue:
            services.accept(
                mess_managers[0],
                StockMovement.objects.filter(mess=messes[0]),
                row.pk,
                "Accepted",
            )

        # 4. Daily consumption for days 6..1 (Mess 10 intentionally skips yesterday = day(1)).
        consume_items = [
            ("Basmati Rice", Decimal("4.000"), Decimal("6.000")),
            ("Wheat Flour (Atta)", Decimal("4.000"), Decimal("6.000")),
            ("Toor Dal", Decimal("1.500"), Decimal("2.500")),
            ("Fresh Milk", Decimal("3.000"), Decimal("5.000")),
            ("Potatoes", Decimal("2.500"), Decimal("4.000")),
            ("Onions", Decimal("2.000"), Decimal("3.000")),
            ("Mustard Oil", Decimal("1.000"), Decimal("2.000")),
        ]
        corrected_target = None
        for offset in range(6, 0, -1):
            is_old = offset > 3
            for idx, (mess, manager) in enumerate(zip(messes, mess_managers, strict=True)):
                if offset == 1 and idx == 9:
                    # Mess 10 has no consumption yesterday for dashboard visibility.
                    continue
                actor = admin if is_old else manager
                rows = []
                for name, low, high in consume_items:
                    qty = Decimal(str(round(rng.uniform(float(low), float(high)), 1)))
                    rows.append({"item": items[name], "quantity": qty})
                saved, _ = services.consume(
                    actor,
                    mess,
                    {
                        "request_id": uuid4(),
                        "date": day(offset),
                        "note": "Backdated daily consumption (demo seed)" if is_old else "",
                        "rows": rows,
                    },
                )
                if offset == 2 and idx == 0:
                    corrected_target = saved[0]

        # 5. One correction (Mess 1 Manager corrects Rice consumption from 2 days ago).
        services.correct(
            mess_managers[0],
            StockMovement.objects.filter(mess=messes[0]),
            corrected_target.pk,
            {
                "request_id": uuid4(),
                "reason": "Weighed 0.5 kg less after checking register",
                "note": "Corrected by Mess 1 Manager",
                "replacement": {"quantity": corrected_target.quantity - Decimal("0.500")},
            },
        )

        # 6. Two pending issues (today and yesterday).
        services.issue(
            store,
            {
                "request_id": uuid4(),
                "date": day(1),
                "mess": messes[0],
                "note": "Pending issue 1",
                "rows": [{"item": items["Tomatoes"], "quantity": Decimal("10.000")}],
            },
        )
        services.issue(
            store,
            {
                "request_id": uuid4(),
                "date": day(0),
                "mess": messes[1],
                "note": "Pending issue 2",
                "rows": [{"item": items["Sugar"], "quantity": Decimal("15.000")}],
            },
        )

        # 7. One disputed issue (left open for Admin review).
        [disputed_row], _ = services.issue(
            store,
            {
                "request_id": uuid4(),
                "date": day(2),
                "mess": messes[2],
                "note": "Disputed issue sample",
                "rows": [{"item": items["Potatoes"], "quantity": Decimal("50.000")}],
            },
        )
        services.dispute(
            mess_managers[2],
            StockMovement.objects.filter(mess=messes[2]),
            disputed_row.pk,
            "Only 45 kg arrived at hostel gate",
        )

        # 8. One resolved loss (cancel + accepted reissue + store waste linked to disputed issue).
        [loss_issue], _ = services.issue(
            store,
            {
                "request_id": uuid4(),
                "date": day(3),
                "mess": messes[3],
                "note": "Onion dispatch for Mess 4",
                "rows": [{"item": items["Onions"], "quantity": Decimal("40.000")}],
            },
        )
        services.dispute(
            mess_managers[3],
            StockMovement.objects.filter(mess=messes[3]),
            loss_issue.pk,
            "Received 35 kg; 5 kg bag torn in transit",
        )
        services.resolve_loss(
            admin,
            StockMovement.objects.filter(type=StockMovement.Type.ISSUE),
            loss_issue.pk,
            {
                "request_id": uuid4(),
                "received_quantity": Decimal("35.000"),
                "note": "5 kg lost in transit",
            },
        )

        # 9. One pending return from Mess 5 to store.
        services.return_stock(
            mess_managers[4],
            messes[4],
            {
                "request_id": uuid4(),
                "date": day(1),
                "note": "Excess sugar returned",
                "rows": [{"item": items["Sugar"], "quantity": Decimal("5.000")}],
            },
        )

        # 10. Store wastage and mess wastage.
        services.waste(
            store,
            None,
            {
                "request_id": uuid4(),
                "date": day(2),
                "note": "Spoiled tomatoes discarded from cold room",
                "rows": [
                    {"item": items["Tomatoes"], "quantity": Decimal("4.500"), "reason": "Spoiled"}
                ],
            },
        )
        services.waste(
            mess_managers[0],
            messes[0],
            {
                "request_id": uuid4(),
                "date": day(1),
                "note": "Damaged sack in Mess 1 store",
                "rows": [
                    {"item": items["Basmati Rice"], "quantity": Decimal("2.000"), "reason": "Rats"}
                ],
            },
        )
        services.waste(
            mess_managers[1],
            messes[1],
            {
                "request_id": uuid4(),
                "date": day(0),
                "note": "Rodent damage in Mess 2",
                "rows": [
                    {"item": items["Basmati Rice"], "quantity": Decimal("1.500"), "reason": "rats "}
                ],
            },
        )
