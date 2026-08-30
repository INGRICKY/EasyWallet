from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('accounts', '0010_biometriccredential_accountsignatory')]
    operations = [
        migrations.AddField(model_name='user', name='date_of_birth', field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name='user', name='gender', field=models.CharField(blank=True, default='', max_length=20)),
        migrations.AddField(model_name='user', name='marital_status', field=models.CharField(blank=True, default='', max_length=30)),
        migrations.AddField(model_name='user', name='occupation', field=models.CharField(blank=True, default='', max_length=120)),
        migrations.AddField(model_name='user', name='address', field=models.CharField(blank=True, default='', max_length=255)),
        migrations.AddField(model_name='user', name='father_name', field=models.CharField(blank=True, default='', max_length=180)),
        migrations.AddField(model_name='user', name='mother_name', field=models.CharField(blank=True, default='', max_length=180)),
        migrations.AddField(model_name='user', name='spouse_name', field=models.CharField(blank=True, default='', max_length=180)),
        migrations.AddField(model_name='user', name='emergency_contact_name', field=models.CharField(blank=True, default='', max_length=180)),
        migrations.AddField(model_name='user', name='emergency_contact_phone', field=models.CharField(blank=True, default='', max_length=50)),
        migrations.AddField(model_name='user', name='emergency_contact_relationship', field=models.CharField(blank=True, default='', max_length=100)),
    ]
