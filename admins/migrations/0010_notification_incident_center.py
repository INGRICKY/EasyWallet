from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [("admins", "0009_sitesettings_separate_policy_documents"), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="Incident", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("reference", models.CharField(editable=False, max_length=24, unique=True)),
            ("title", models.CharField(max_length=180)), ("category", models.CharField(default="Systeme", max_length=80)),
            ("description", models.TextField()),
            ("priority", models.CharField(choices=[("low","Faible"),("medium","Moyenne"),("high","Haute"),("critical","Critique")], default="medium", max_length=16)),
            ("status", models.CharField(choices=[("open","Ouvert"),("in_progress","En cours"),("resolved","Resolu"),("closed","Ferme")], default="open", max_length=20)),
            ("resolution_notes", models.TextField(blank=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("updated_at", models.DateTimeField(auto_now=True)), ("resolved_at", models.DateTimeField(blank=True, null=True)),
            ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assigned_incidents", to=settings.AUTH_USER_MODEL)),
            ("reported_by", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reported_incidents", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering":["-created_at","-pk"]}),
        migrations.CreateModel(name="SystemNotification", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("category", models.CharField(choices=[("transaction","Transaction"),("security","Securite"),("kyc","KYC"),("payroll","Payroll"),("system","Systeme"),("incident","Incident"),("maintenance","Maintenance"),("information","Information")], default="information", max_length=24)),
            ("severity", models.CharField(choices=[("info","Info"),("success","Succes"),("warning","Attention"),("critical","Critique")], default="info", max_length=16)),
            ("title", models.CharField(max_length=180)), ("message", models.TextField()), ("source", models.CharField(blank=True, max_length=120)),
            ("action_url", models.CharField(blank=True, max_length=300)), ("is_read", models.BooleanField(default=False)), ("is_archived", models.BooleanField(default=False)),
            ("resolved_at", models.DateTimeField(blank=True, null=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("recipient", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="easywallet_notifications", to=settings.AUTH_USER_MODEL)),
        ], options={"ordering":["-created_at","-pk"]}),
        migrations.AddIndex(model_name="systemnotification", index=models.Index(fields=["recipient","is_read","created_at"], name="admins_syst_recipie_2ca7d5_idx")),
    ]
