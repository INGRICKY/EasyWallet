from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('accounts', '0013_user_id_document_back_photo')]
    operations = [
        migrations.AddField('user','id_document_type',models.CharField(blank=True,default='',max_length=30)),
        migrations.AddField('user','id_document_number',models.CharField(blank=True,default='',max_length=100)),
        migrations.AddField('user','id_document_issue_date',models.DateField(blank=True,null=True)),
        migrations.AddField('user','id_document_expiry_date',models.DateField(blank=True,null=True)),
        migrations.AddField('user','kyc_document_status',models.CharField(blank=True,default='PENDING',max_length=30)),
        migrations.AddField('user','kyc_document_score',models.PositiveSmallIntegerField(default=0)),
        migrations.AddField('user','kyc_document_notes',models.TextField(blank=True,default='')),
        migrations.AddField('user','kyc_document_checked_at',models.DateTimeField(blank=True,null=True)),
    ]
