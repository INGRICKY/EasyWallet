from django.db import migrations, models


def copy_legacy_policy(apps, schema_editor):
    SiteSettings = apps.get_model("admins", "SiteSettings")
    for settings in SiteSettings.objects.all():
        if settings.policy_document:
            # Preserve the existing policy as the client policy by default.
            # Admin can then upload the role-specific replacements independently.
            settings.policy_client_document = settings.policy_document
            settings.save(update_fields=["policy_client_document"])


class Migration(migrations.Migration):
    dependencies = [("admins", "0008_alter_sitesettings_appearance_mode_and_more")]
    operations = [
        migrations.AddField(model_name="sitesettings", name="policy_client_document", field=models.FileField(blank=True, null=True, upload_to="site/docs/policies/clients/")),
        migrations.AddField(model_name="sitesettings", name="policy_agent_document", field=models.FileField(blank=True, null=True, upload_to="site/docs/policies/agents/")),
        migrations.AddField(model_name="sitesettings", name="policy_admin_document", field=models.FileField(blank=True, null=True, upload_to="site/docs/policies/admins/")),
        migrations.RunPython(copy_legacy_policy, migrations.RunPython.noop),
    ]
