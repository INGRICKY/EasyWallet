from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0008_profile_employee_status"),
    ]

    operations = [
        migrations.AddField(
            model_name="profile",
            name="employee_payroll_amount",
            field=models.FloatField(default=0),
        ),
    ]
