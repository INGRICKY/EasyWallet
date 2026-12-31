from django.db import migrations


def set_default_brand(apps, schema_editor):
    Enterprise = apps.get_model("enterprises", "Enterprise")
    EnterpriseSettings = apps.get_model("enterprises", "EnterpriseSettings")
    enterprise = Enterprise.objects.filter(is_default=True).first()
    if enterprise is not None:
        Enterprise.objects.filter(pk=enterprise.pk, display_name="EasyWallet").update(
            legal_name="Colbert Auto Parts",
            display_name="Colbert Auto Parts",
        )
        EnterpriseSettings.objects.filter(
            enterprise=enterprise, site_name="EasyWallet"
        ).update(site_name="Colbert Auto Parts")


class Migration(migrations.Migration):
    dependencies = [("enterprises", "0001_initial")]
    operations = [migrations.RunPython(set_default_brand, migrations.RunPython.noop)]
