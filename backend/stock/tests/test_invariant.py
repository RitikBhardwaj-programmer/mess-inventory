"""Plan section 6: after random operations, `balance()` equals an independent sum of the ledger,
and no balance is negative.

The independent sum reads the raw rows and follows the spec's "Stock rules" in plain Python. It
shares no code with the service.
"""

import random
from collections import Counter, defaultdict
from decimal import Decimal

import pytest

from stock import services
from stock.models import StockMovement
from stock.tests.helpers import (
    ADJUSTMENTS,
    CONSUMPTION,
    ISSUES,
    MOVEMENTS,
    RECEIPTS,
    RETURNS,
    WASTAGE,
    correction,
    days_ago,
    entry,
    post,
)

pytestmark = pytest.mark.django_db

SEEDS, STEPS = 5, 120


def independent_sum():
    """{(item id, mess id or None for the store): quantity}, from scratch."""
    rows = {row["id"]: row for row in StockMovement.objects.values()}
    totals = defaultdict(Decimal)

    def apply(row, sign):
        store, at_mess = (row["item_id"], None), (row["item_id"], row["mess_id"])
        quantity = sign * row["quantity"]
        match row["type"]:
            case "RECEIPT":
                totals[store] += quantity
            case "ISSUE":
                if row["status"] != "CANCELLED":
                    totals[store] -= quantity
                if row["status"] == "ACCEPTED":
                    totals[at_mess] += quantity
            case "RETURN":
                if row["status"] == "ACCEPTED":
                    totals[store] += quantity
                if row["status"] != "CANCELLED":
                    totals[at_mess] -= quantity
            case "CONSUME" | "WASTE":
                totals[at_mess] -= quantity
            case "ADJUST":
                totals[at_mess] += quantity if row["direction"] == "INCREASE" else -quantity
            case "REVERSAL":
                apply(rows[row["reverses_id"]], -sign)

    for row in rows.values():
        apply(row, 1)
    return totals


class Game:
    """Makes random requests. Many are refused, which must change nothing."""

    def __init__(self, seed, clients, vendor, items, messes):
        self.random = random.Random(seed)  # noqa: S311 - repeatable, not secret.
        self.clients, self.vendor, self.items, self.messes = clients, vendor, items, messes
        # The columns that accepted corrections really changed.
        self.changed = Counter()
        # (type, status) of the rows that replaced an accepted issue or return.
        self.handovers = Counter()

    def rows(self, **fields):
        items = self.random.sample(self.items, self.random.randint(1, len(self.items)))
        rows = []
        for item in items:
            whole = not item.unit.allows_decimal
            quantity = Decimal(self.random.randint(1, 30000)) / 1000
            quantity = quantity.to_integral_value() + 1 if whole else quantity
            rows.append({"item": item.pk, "quantity": str(quantity), **fields})
        return rows

    def date(self):
        return days_ago(self.random.randint(0, 3))

    def any_row(self, **conditions):
        ids = StockMovement.objects.filter(**conditions).order_by("pk").values_list("pk", flat=True)
        return self.random.choice(list(ids)) if ids else None

    def receipt(self):
        body = entry(self.rows(), vendor=self.vendor.pk, date=self.date())
        return post(self.clients["store"], RECEIPTS, body)

    def issue(self):
        mess = self.random.choice(self.messes)
        return post(
            self.clients["store"], ISSUES, entry(self.rows(), mess=mess.pk, date=self.date())
        )

    def mess_entry(self, url, **fields):
        mess = self.random.choice(self.messes)
        return post(self.clients[mess.pk], url, entry(self.rows(**fields), date=self.date()))

    def consume(self):
        return self.mess_entry(CONSUMPTION)

    def return_stock(self):
        return self.mess_entry(RETURNS)

    def waste_at_mess(self):
        return self.mess_entry(WASTAGE, reason="spoiled")

    def waste_at_store(self):
        return post(self.clients["store"], WASTAGE, entry(self.rows(reason="rats")))

    def adjust(self):
        place = self.random.choice([None, *[mess.pk for mess in self.messes]])
        direction = self.random.choice(["INCREASE", "DECREASE"])
        rows = self.rows(reason="count", direction=direction)
        return post(self.clients["admin"], ADJUSTMENTS, entry(rows, mess=place))

    def answer(self, type_, status, actions, client=None):
        pk = self.any_row(type=type_, status=status)
        if pk is None:
            return None
        mess_id = StockMovement.objects.get(pk=pk).mess_id
        client = self.clients[client or mess_id]
        url = {"ISSUE": ISSUES, "RETURN": RETURNS}[type_]
        body = {"note": "checked"}
        action = self.random.choice(actions)
        if action == "resolve-loss":
            received = self.random.randint(0, 12)
            body = {**correction(), **body, "received_quantity": str(received)}
        return post(client, f"{url}{pk}/{action}/", body)

    def answer_issue(self):
        return self.answer("ISSUE", "PENDING", ["accept", "accept", "dispute"])

    def cancel_issue(self):
        return self.answer("ISSUE", "PENDING", ["cancel"], "store")

    def resolve_issue(self):
        actions = ["resolve-cancel", "resolve-confirm", "resolve-loss", "resolve-loss"]
        return self.answer("ISSUE", "DISPUTED", actions, "admin")

    def answer_return(self):
        return self.answer("RETURN", "PENDING", ["accept", "accept", "dispute"], "store")

    def cancel_return(self):
        return self.answer("RETURN", "PENDING", ["cancel"])

    def resolve_return(self):
        return self.answer("RETURN", "DISPUTED", ["resolve-cancel", "resolve-confirm"], "admin")

    def correct(self):
        # The type first: otherwise the rare types would hardly ever be corrected. The types
        # with a rule of their own more often.
        types = ["RECEIPT", "CONSUME", "WASTE", *["ISSUE", "RETURN", "ADJUST"] * 2]
        type_ = self.random.choice(types)
        # A row that is already corrected, or a handover that is not accepted, would always be
        # refused (see AC8).
        status = "ACCEPTED" if type_ in ("ISSUE", "RETURN") else ""
        pk = self.any_row(type=type_, status=status, reversal__isnull=True)
        if pk is None:
            return None
        options = {
            "quantity": str(self.random.randint(1, 30)),
            "item": self.random.choice(self.items).pk,
            "date": self.date(),
        }
        if type_ == "ISSUE":
            options["mess"] = self.random.choice(self.messes).pk
        if type_ == "ADJUST":
            options["direction"] = self.random.choice(["INCREASE", "DECREASE"])
        # No field at all: only reverse.
        fields = self.random.sample(sorted(options), self.random.randint(0, len(options)))
        body = correction(replacement={name: options[name] for name in fields} or None)
        response = post(self.clients["admin"], f"{MOVEMENTS}{pk}/correct/", body)
        if response.status_code == 201:
            old = StockMovement.objects.values().get(pk=pk)
            for new in StockMovement.objects.filter(
                pk__in=[row["id"] for row in response.json()["movements"][1:]]
            ).values():
                columns = ("item_id", "quantity", "mess_id", "date", "direction")
                self.changed.update(name for name in columns if new[name] != old[name])
                if type_ in ("ISSUE", "RETURN"):
                    same = (new["item_id"], new["mess_id"]) == (old["item_id"], old["mess_id"])
                    assert new["status"] == ("ACCEPTED" if same else "PENDING")
                    self.handovers[type_, new["status"]] += 1
        return response


OPERATIONS = [
    "receipt",
    "receipt",
    "issue",
    "issue",
    "issue",
    "answer_issue",
    "answer_issue",
    "answer_issue",
    "cancel_issue",
    "resolve_issue",
    "consume",
    "consume",
    "return_stock",
    "return_stock",
    "answer_return",
    "answer_return",
    "cancel_return",
    "resolve_return",
    "waste_at_mess",
    "waste_at_store",
    "adjust",
    "correct",
    "correct",
    "correct",
    "correct",
    "correct",
]


def check(items, messes, one_by_one=False):
    expected = independent_sum()
    for mess in (None, *messes):
        location = services.STORE if mess is None else mess
        shown = services.balances(location)
        for item in items:
            total = expected[item.pk, mess.pk if mess else None]
            assert shown.get(item.pk, 0) == total
            assert total >= 0
            if one_by_one:
                assert services.balance(item, location) == total
    return expected


def check_one_consumption_per_date():
    in_force = StockMovement.objects.filter(type="CONSUME", reversal__isnull=True)
    keys = list(in_force.values_list("mess", "item", "date"))
    assert len(keys) == len(set(keys))


def test_balances_match_an_independent_sum_after_random_operations(
    admin, store, mess, other_mess, mess_a, mess_b, vendor, rice, dal, eggs
):
    items, messes = [rice, dal, eggs], [mess_a, mess_b]
    clients = {"admin": admin, "store": store, mess_a.pk: mess, mess_b.pk: other_mess}
    done, changed, handovers = Counter(), Counter(), Counter()

    for seed in range(SEEDS):
        game = Game(seed, clients, vendor, items, messes)
        before = check(items, messes)
        for _ in range(STEPS):
            operation = game.random.choice(OPERATIONS)
            response = getattr(game, operation)()
            after = check(items, messes)
            if response is None:
                continue
            assert response.status_code in (200, 201, 400), response.content
            if response.status_code == 400:
                assert after == before, operation
                done["refused"] += 1
            else:
                done[operation] += 1
            before = after
        check(items, messes, one_by_one=True)
        check_one_consumption_per_date()
        changed += game.changed
        handovers += game.handovers

    # The test is only worth something if every kind of operation really happened.
    assert set(OPERATIONS) | {"refused"} == set(done), done
    assert set(changed) == {"item_id", "quantity", "mess_id", "date", "direction"}, changed
    assert {("ISSUE", "ACCEPTED"), ("ISSUE", "PENDING"), ("RETURN", "ACCEPTED")} <= set(
        handovers
    ), handovers
    reversed_types = set(
        StockMovement.objects.filter(type="REVERSAL").values_list("reverses__type", flat=True)
    )
    assert reversed_types == {"RECEIPT", "ISSUE", "RETURN", "CONSUME", "WASTE", "ADJUST"}
    assert StockMovement.objects.filter(reason="lost in transit").exists()
