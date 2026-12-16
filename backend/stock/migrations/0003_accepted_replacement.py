"""The Admin's correction of an accepted issue or return counts at once.

Migration 0002 let an issue or a return start as accepted only as the reissue of "Resolve as
loss". Now the replacement in a correction can, too. The link needs no new column: the reversal
and the replacement belong to one `StockRequest`. The trigger allows the row only if
- its request holds the reversal of an accepted row of the same type, item and mess, and
- its request holds no other issue or return, so that one reversal allows one accepted row.

The reversal row is locked for the second check: two inserts at once run one after the other.

Only the first rule in the function changes. The rest is the same as in 0002, and going back
restores the function of 0002.
"""

from django.db import migrations

GUARD = """
CREATE OR REPLACE FUNCTION stock_movement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    target stock_stockmovement%ROWTYPE;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'A stock movement cannot be deleted.'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;

    IF TG_OP = 'UPDATE' THEN
        IF (to_jsonb(NEW) - 'status') IS DISTINCT FROM (to_jsonb(OLD) - 'status') THEN
            RAISE EXCEPTION 'Only the status of a stock movement can change.'
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF NEW.status <> OLD.status AND NOT (
            (OLD.status = 'PENDING' AND NEW.status IN ('ACCEPTED', 'DISPUTED', 'CANCELLED'))
            OR (OLD.status = 'DISPUTED' AND NEW.status IN ('ACCEPTED', 'CANCELLED'))
        ) THEN
            RAISE EXCEPTION 'A stock movement cannot go from % to %.', OLD.status, NEW.status
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.type IN ('ISSUE', 'RETURN') AND NEW.status <> 'PENDING'
            AND NOT (NEW.status = 'ACCEPTED' AND NEW.disputed_issue_id IS NOT NULL) THEN
{start}    END IF;

    IF NEW.reverses_id IS NOT NULL THEN
        SELECT * INTO target FROM stock_stockmovement WHERE id = NEW.reverses_id;
        IF NOT FOUND
            OR target.type = 'REVERSAL'
            OR target.status NOT IN ('', 'ACCEPTED')
            OR (target.item_id, target.quantity, target.mess_id, target.date)
                IS DISTINCT FROM (NEW.item_id, NEW.quantity, NEW.mess_id, NEW.date) THEN
            RAISE EXCEPTION 'A reversal must match a movement that is in force.'
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;
"""

REFUSE = """\
        RAISE EXCEPTION 'An issue or a return starts as pending.'
            USING ERRCODE = 'integrity_constraint_violation';
"""

REFUSE_UNLESS_REPLACEMENT = """\
        PERFORM 1
        FROM stock_stockmovement reversal
        JOIN stock_stockmovement reversed ON reversed.id = reversal.reverses_id
        WHERE NEW.status = 'ACCEPTED'
            AND reversal.request_id = NEW.request_id
            AND reversed.status = 'ACCEPTED'
            AND reversed.type = NEW.type
            AND reversed.item_id = NEW.item_id
            AND reversed.mess_id = NEW.mess_id
        FOR NO KEY UPDATE OF reversal;
        IF NOT FOUND OR EXISTS (
            SELECT 1 FROM stock_stockmovement
            WHERE request_id = NEW.request_id AND type IN ('ISSUE', 'RETURN')
        ) THEN
            RAISE EXCEPTION 'An issue or a return starts as pending.'
                USING ERRCODE = 'integrity_constraint_violation';
        END IF;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("stock", "0002_append_only"),
    ]

    operations = [
        migrations.RunSQL(
            GUARD.replace("{start}", REFUSE_UNLESS_REPLACEMENT),
            GUARD.replace("{start}", REFUSE),
        ),
    ]
