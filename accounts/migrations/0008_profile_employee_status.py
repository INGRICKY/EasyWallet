from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_remove_profile_preferred_language_alter_user_email"),
    ]

    operations = [
        migrations.AddField(
            model_name="profile",
            name="employee_status",
            field=models.CharField(
                blank=True,
                choices=[
                    ("CASHIER", "Caissier(ere)"),
                    ("ACCOUNTANT", "Comptable"),
                    ("SECRETARY", "Secretaire"),
                    ("HUMAN_RESOURCES", "Ressource humaine"),
                ],
                default="",
                max_length=50,
            ),
        ),
    ]
