from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('poll', '0020_alter_poll_allow_unauthenticated_vote_changes'),
    ]

    operations = [
        #migrations.RemoveField(
        #    model_name='poll',
        #    name='send_mail',
        #),
        migrations.AlterField(
            model_name='vote',
            name='assigned_by',
            field=models.ForeignKey(
                null=True,
                on_delete=models.SET_NULL,
                related_name='assigning',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
