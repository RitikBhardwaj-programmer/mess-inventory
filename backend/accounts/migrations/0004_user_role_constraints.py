from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0003_existing_user_roles'),
    ]

    operations = [
        migrations.AddConstraint(
            model_name='user',
            constraint=models.CheckConstraint(condition=models.Q(('role__in', ['ADMIN', 'STORE_MANAGER', 'MESS_MANAGER'])), name='accounts_user_role_valid'),
        ),
        migrations.AddConstraint(
            model_name='user',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('mess__isnull', False), ('role', 'MESS_MANAGER')), models.Q(models.Q(('role', 'MESS_MANAGER'), _negated=True), ('mess__isnull', True)), _connector='OR'), name='accounts_user_mess_matches_role'),
        ),
        migrations.AddConstraint(
            model_name='user',
            constraint=models.UniqueConstraint(condition=models.Q(('is_active', True), ('role', 'STORE_MANAGER')), fields=('role',), name='accounts_user_one_active_store_manager'),
        ),
        migrations.AddConstraint(
            model_name='user',
            constraint=models.UniqueConstraint(condition=models.Q(('is_active', True), ('role', 'MESS_MANAGER')), fields=('mess',), name='accounts_user_one_active_manager_per_mess'),
        ),
    ]
