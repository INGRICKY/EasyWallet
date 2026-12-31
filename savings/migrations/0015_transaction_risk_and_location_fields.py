from django.db import migrations, models


def add_missing_transaction_columns(apps, schema_editor):
    # Older SQLite databases may already have some of these columns. Keep
    # those values and add only missing columns, using the active DB dialect.
    table = "savings_transaction"
    connection = schema_editor.connection
    definitions = {
        "sqlite": {
            "risk_flags": "text NOT NULL DEFAULT '[]'",
            "risk_score": "smallint unsigned NOT NULL DEFAULT 0",
            "latitude": "decimal NULL",
            "longitude": "decimal NULL",
            "location_accuracy": "REAL NULL",
        },
        "postgresql": {
            "risk_flags": "jsonb NOT NULL DEFAULT '[]'::jsonb",
            "risk_score": 'smallint NOT NULL DEFAULT 0 CHECK ("risk_score" >= 0)',
            "latitude": "numeric(9,6) NULL",
            "longitude": "numeric(9,6) NULL",
            "location_accuracy": "double precision NULL",
        },
    }
    if connection.vendor not in definitions:
        raise NotImplementedError(
            f"Transaction risk/location migration does not support {connection.vendor}."
        )

    quote = schema_editor.quote_name
    with connection.cursor() as cursor:
        existing = {
            field.name
            for field in connection.introspection.get_table_description(cursor, table)
        }
        for column, definition in definitions[connection.vendor].items():
            if column not in existing:
                cursor.execute(
                    f"ALTER TABLE {quote(table)} ADD COLUMN {quote(column)} {definition}"
                )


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
