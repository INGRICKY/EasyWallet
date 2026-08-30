from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [("accounts", "0012_accountsignatory_photo")]
    operations = [migrations.AddField(model_name="user", name="id_document_back_photo", field=models.ImageField(blank=True, null=True, upload_to="users/id_documents/"))]
