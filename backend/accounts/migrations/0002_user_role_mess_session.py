import django.db.models.deletion
from django.db import migrations, models

import accounts.models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
        ('catalog', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='mess',
            field=models.ForeignKey(blank=True, help_text='Only for a Mess Manager.', null=True, on_delete=django.db.models.deletion.PROTECT, related_name='managers', to='catalog.mess'),
        ),
        migrations.AddField(
            model_name='user',
            name='must_change_password',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='user',
            name='role',
            # One-off value for existing rows; 0003 corrects them.
            field=models.CharField(choices=[('ADMIN', 'Admin'), ('STORE_MANAGER', 'Store Manager'), ('MESS_MANAGER', 'Mess Manager')], default='STORE_MANAGER', max_length=20),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='user',
            name='session_version',
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AlterField(
            model_name='user',
            name='email',
            field=models.EmailField(max_length=254, unique=True, validators=[accounts.models.validate_email_domain], verbose_name='email address'),
        ),
    ]
