from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("devices", "0001_initial")]

    operations = [
        migrations.AddConstraint(
            model_name="devicejob",
            constraint=models.UniqueConstraint(
                condition=models.Q(state__in=["created", "accepted", "printing", "completed"]),
                fields=("created_by", "installation_id", "plan", "payload_digest"),
                name="uniq_active_device_print_snapshot",
            ),
        ),
    ]
