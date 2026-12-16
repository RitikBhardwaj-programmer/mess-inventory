"""Triggers for the ledger rules that a CHECK constraint cannot express.

A CHECK sees only the new row. These rules compare it with the old row or with another row:
- A movement is never deleted, and only its status changes, along the allowed steps.
- An issue or a return starts as pending. The exception is the reissue of "Resolve as loss".
- A reversal has the item, quantity, location and date of the row it reverses, and that row is in
  force (not itself a reversal, and not pending, disputed or cancelled).
- Events and requests never change.

TRUNCATE does not fire row triggers, so the test database can still be emptied.
"""

from django.db import migrations

CREATE = """
CREATE FUNCTION stock_movement_guard() RETURNS trigger LANGUAGE plpgsql AS $$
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
        RAISE EXCEPTION 'An issue or a return starts as pending.'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;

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

CREATE TRIGGER stock_movement_guard
    BEFORE INSERT OR UPDATE OR DELETE ON stock_stockmovement
    FOR EACH ROW EXECUTE FUNCTION stock_movement_guard();

CREATE FUNCTION stock_refuse_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Rows of % never change.', TG_TABLE_NAME
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;

CREATE TRIGGER stock_event_append_only
    BEFORE UPDATE OR DELETE ON stock_movementevent
    FOR EACH ROW EXECUTE FUNCTION stock_refuse_change();

CREATE TRIGGER stock_request_append_only
    BEFORE UPDATE OR DELETE ON stock_stockrequest
    FOR EACH ROW EXECUTE FUNCTION stock_refuse_change();
"""

DROP = """
DROP TRIGGER stock_request_append_only ON stock_stockrequest;
DROP TRIGGER stock_event_append_only ON stock_movementevent;
DROP FUNCTION stock_refuse_change();
DROP TRIGGER stock_movement_guard ON stock_stockmovement;
DROP FUNCTION stock_movement_guard();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("stock", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(CREATE, DROP),
    ]
