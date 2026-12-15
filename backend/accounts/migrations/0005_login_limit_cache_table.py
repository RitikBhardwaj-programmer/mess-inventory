"""Create the table of config/cache.py, which holds the login limit.

As a migration and not as a separate `createcachetable` step, because without the table every
login fails. The command does nothing if the table exists.
"""

from django.core.management import call_command
from django.db import migrations

TABLE = 'django_cache'


def create_table(apps, schema_editor):
    call_command('createcachetable', TABLE, database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0004_user_role_constraints'),
    ]

    operations = [
        migrations.RunPython(create_table, migrations.RunPython.noop),
    ]
