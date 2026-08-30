from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0011_user_kyc_family_fields')]

    operations = [
        migrations.AddField(
            model_name='accountsignatory',
            name='photo',
            field=models.ImageField(blank=True, null=True, upload_to='users/signatories/photos/'),
        ),
    ]
