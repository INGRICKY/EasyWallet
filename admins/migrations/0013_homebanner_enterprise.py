import django.db.models.deletion
from django.db import migrations, models


def assign_existing_banners(apps, schema_editor):
    Enterprise = apps.get_model("enterprises", "Enterprise")
    HomeBanner = apps.get_model("admins", "HomeBanner")
    default = Enterprise.objects.filter(is_default=True).order_by("pk").first()
    if default is None:
        default = Enterprise.objects.order_by("pk").first()
    if default is not None:
        HomeBanner.objects.filter(enterprise__isnull=True).update(enterprise=default)


class Migration(migrations.Migration):
    dependencies = [
        ("admins", "0012_rename_admins_syst_recipie_2ca7d5_idx_admins_syst_recipie_286005_idx"),
        ("enterprises", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="homebanner",
            name="enterprise",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="home_banners",
                to="enterprises.enterprise",
            ),
        ),
        migrations.RunPython(assign_existing_banners, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="homebanner",
            name="enterprise",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="home_banners",
                to="enterprises.enterprise",
            ),
        ),
    ]

