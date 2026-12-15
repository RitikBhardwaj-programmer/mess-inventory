"""Give the users of stage 1 a role.

Stage 1 could only make accounts with `createsuperuser`, so a superuser is an Admin. Nobody
recorded a role for any other account: it is deactivated, not guessed. An Admin can give it a
role and activate it.
"""

from django.db import migrations


def set_roles(apps, schema_editor):
    users = apps.get_model('accounts', 'User').objects.using(schema_editor.connection.alias)
    users.filter(is_superuser=True).update(role='ADMIN')
    users.filter(is_superuser=False).update(is_active=False)


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_user_role_mess_session'),
    ]

    operations = [
        # Going back needs nothing here: 0002 drops the role column.
        migrations.RunPython(set_roles, migrations.RunPython.noop),
    ]
