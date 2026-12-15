"""The shared cache: Django's database cache with a safe `incr` (from College Helpdesk).

The login limit needs one counter shared by every server process. Django's `DatabaseCache`
inherits a generic `incr` that reads and then writes: parallel requests can read the same
value, and the write resets the expiry to the default timeout (300 s), which would cut the
15-minute login window short. This `incr` locks the row and changes only the value.
"""

import base64
import pickle

from django.core.cache.backends.db import DatabaseCache
from django.db import connections, router, transaction
from django.utils import timezone


class AtomicDatabaseCache(DatabaseCache):
    def incr(self, key, delta=1, version=None):
        cache_key = self.make_and_validate_key(key, version=version)
        db = router.db_for_write(self.cache_model_class)
        connection = connections[db]
        quote = connection.ops.quote_name
        table, key_column = quote(self._table), quote("cache_key")
        value_column, expires_column = quote("value"), quote("expires")
        now = connection.ops.adapt_datetimefield_value(timezone.now())
        # Only quoted identifiers are formatted into the SQL; values are parameters.
        select = (
            f"SELECT {value_column} FROM {table} "  # noqa: S608
            f"WHERE {key_column} = %s AND {expires_column} > %s FOR UPDATE"
        )
        update = f"UPDATE {table} SET {value_column} = %s WHERE {key_column} = %s"  # noqa: S608
        with transaction.atomic(using=db), connection.cursor() as cursor:
            cursor.execute(select, [cache_key, now])
            row = cursor.fetchone()
            if row is None:
                raise ValueError(f"Key '{key}' not found")
            # Same encoding as DatabaseCache; only this application writes the table.
            new_value = pickle.loads(base64.b64decode(row[0].encode())) + delta  # noqa: S301
            encoded = base64.b64encode(pickle.dumps(new_value, self.pickle_protocol))
            cursor.execute(update, [encoded.decode("latin1"), cache_key])
        return new_value


# Migration accounts/0005 creates the table. MAX_ENTRIES is well above the default 300,
# so that many made-up emails cannot easily push a real login counter out of the cache.
SHARED_CACHES = {
    "default": {
        "BACKEND": "config.cache.AtomicDatabaseCache",
        "LOCATION": "django_cache",
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    }
}
