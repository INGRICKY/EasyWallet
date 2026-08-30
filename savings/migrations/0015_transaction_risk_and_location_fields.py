from django.db import migrations, models


def add_missing_transaction_columns(apps, schema_editor):
    table = "savings_transaction"
    existing = {
        row[1]
        for row in schema_editor.connection.cursor().execute(f"PRAGMA table_info({table})").fetchall()
    }
    statements = {
        "risk_flags": "ALTER TABLE savings_transaction ADD COLUMN risk_flags text NOT NULL DEFAULT '[]'",
        "risk_score": "ALTER TABLE savings_transaction ADD COLUMN risk_score smallint unsigned NOT NULL DEFAULT 0",
        "latitude": "ALTER TABLE savings_transaction ADD COLUMN latitude decimal NULL",
        "longitude": "ALTER TABLE savings_transaction ADD COLUMN longitude decimal NULL",
        "location_accuracy": "ALTER TABLE savings_transaction ADD COLUMN location_accuracy REAL NULL",
    }
    with schema_editor.connection.cursor() as cursor:
        for column, statement in statements.items():
            if column not in existing:
                cursor.execute(statement)


class Migration(migrations.Migration):
    dependencies = [
        ("savings", "0014_passbookprintersettings"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunPython(add_missing_transaction_columns, migrations.RunPython.noop),
            ],
            state_operations=[
                migrations.AddField(
                    model_name="transaction",
                    name="risk_flags",
                    field=models.JSONField(blank=True, default=list),
                ),
                migrations.AddField(
                    model_name="transaction",
                    name="risk_score",
                    field=models.PositiveSmallIntegerField(default=0),
                ),
                migrations.AddField(
                    model_name="transaction",
                    name="latitude",
                    field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
                ),
                migrations.AddField(
                    model_name="transaction",
                    name="longitude",
                    field=models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
                ),
                migrations.AddField(
                    model_name="transaction",
                    name="location_accuracy",
                    field=models.FloatField(blank=True, null=True),
                ),
            ],
        ),
    ]
