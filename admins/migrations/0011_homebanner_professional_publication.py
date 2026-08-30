from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('admins', '0010_notification_incident_center')]
    operations = [
        migrations.AddField(model_name='homebanner', name='mobile_image', field=models.ImageField(blank=True, null=True, upload_to='home_banners/mobile/')),
        migrations.AddField(model_name='homebanner', name='image_alt', field=models.CharField(blank=True, max_length=180)),
        migrations.AddField(model_name='homebanner', name='publish_from', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='homebanner', name='publish_until', field=models.DateTimeField(blank=True, null=True)),
    ]
