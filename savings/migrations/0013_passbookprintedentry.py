from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('savings', '0012_alter_planconfiguration_amount_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='PassbookPrintedEntry',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('entry_index', models.PositiveIntegerField(default=0)),
                ('printed_at', models.DateTimeField(auto_now_add=True)),
                ('plan', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='printed_passbook_entries', to='savings.savingplans')),
                ('printed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='passbook_lines_printed', to=settings.AUTH_USER_MODEL)),
                ('transaction', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='printed_passbook_entries', to='savings.transaction')),
            ],
            options={'ordering': ['printed_at', 'pk']},
        ),
        migrations.AddConstraint(
            model_name='passbookprintedentry',
            constraint=models.UniqueConstraint(fields=('plan', 'transaction', 'entry_index'), name='uniq_passbook_printed_line'),
        ),
    ]
