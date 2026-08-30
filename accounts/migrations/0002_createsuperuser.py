import logging
from django.db import migrations
from django.conf import settings
from django.contrib.auth.hashers import make_password
logger = logging.getLogger(__name__)

def generate_superuser(apps, schema_editor):
    USERNAME = settings.ADMIN_USER
    PASSWORD = settings.ADMIN_PASSWORD

    # Never create a privileged account from hard-coded/default credentials.
    if not USERNAME or not PASSWORD:
        logger.info("ADMIN_USER/ADMIN_PASSWORD not configured; skipping bootstrap superuser")
        return

    user_model = apps.get_model("accounts", "User")

    if not user_model.objects.filter(email=USERNAME).exists():
        logger.info("Creating new superuser")
        user_model.objects.create(
            email=USERNAME,
            password=make_password(PASSWORD),
            is_staff=True,
            is_superuser=True,
            is_active=True,
            telephone="00000000",
            nif_or_cin="SYSTEM_ADMIN",
        )
    else:
        logger.info("Superuser already created!")


class Migration(migrations.Migration):
   dependencies = [("accounts", "0001_initial",)]

   operations = [migrations.RunPython(generate_superuser)]
