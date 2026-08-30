from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [
        ('savings', '0013_passbookprintedentry'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.CreateModel(
            name='PassbookPrinterSettings',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('page_width_mm', models.DecimalField(decimal_places=2, default=148, max_digits=6)),
                ('page_height_mm', models.DecimalField(decimal_places=2, default=105, max_digits=6)),
                ('top_offset_mm', models.DecimalField(decimal_places=2, default=12, max_digits=6)),
                ('left_offset_mm', models.DecimalField(decimal_places=2, default=8, max_digits=6)),
                ('right_margin_mm', models.DecimalField(decimal_places=2, default=6, max_digits=6)),
                ('bottom_margin_mm', models.DecimalField(decimal_places=2, default=6, max_digits=6)),
                ('row_height_mm', models.DecimalField(decimal_places=2, default=7, max_digits=5)),
                ('rows_per_page', models.PositiveSmallIntegerField(default=10)),
                ('font_size_pt', models.DecimalField(decimal_places=1, default=7.5, max_digits=4)),
                ('show_print_header', models.BooleanField(default=False)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='passbook_printer_settings', to=settings.AUTH_USER_MODEL)),
            ],
            options={'verbose_name': 'Calibration imprimante livret', 'verbose_name_plural': 'Calibrations imprimante livret'},
        ),
    ]
