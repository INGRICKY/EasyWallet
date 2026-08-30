from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('accounts', '0015_user_kyc_ocr')]

    operations = [
        migrations.AddField(model_name='user', name='spouse_phone', field=models.CharField(blank=True, default='', max_length=50)),
        migrations.AddField(model_name='user', name='marriage_date', field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name='user', name='children_count', field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name='user', name='children_names', field=models.TextField(blank=True, default='')),
        migrations.AddField(model_name='user', name='dependents_count', field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name='user', name='education_level', field=models.CharField(blank=True, default='', max_length=80)),
        migrations.AddField(model_name='user', name='housing_status', field=models.CharField(blank=True, default='', max_length=40)),
    ]
