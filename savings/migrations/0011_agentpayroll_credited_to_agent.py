from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('savings', '0010_transaction_recipient_transaction_sender'),
    ]

    operations = [
        migrations.AddField(
            model_name='agentpayroll',
            name='credited_to_agent',
            field=models.BooleanField(default=False),
        ),
    ]
