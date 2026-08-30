from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('accounts', '0014_user_kyc_document_verification')]
    operations = [
        migrations.AddField('user','kyc_ocr_confidence',models.PositiveSmallIntegerField(default=0)),
        migrations.AddField('user','kyc_ocr_match_status',models.CharField(blank=True,default='NOT_RUN',max_length=30)),
        migrations.AddField('user','kyc_ocr_extracted',models.JSONField(blank=True,default=dict)),
    ]
