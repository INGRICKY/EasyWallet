from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('accounts', '0009_profile_employee_payroll_amount')]
    operations = [
        migrations.CreateModel(
            name='BiometricCredential',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('credential_id', models.BinaryField(unique=True)),
                ('public_key', models.BinaryField()),
                ('sign_count', models.PositiveBigIntegerField(default=0)),
                ('name', models.CharField(default='Appareil biométrique', max_length=100)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('last_used_at', models.DateTimeField(blank=True, null=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='biometric_credentials', to='accounts.user')),
            ],
        ),
        migrations.CreateModel(
            name='AccountSignatory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('full_name', models.CharField(max_length=180)),
                ('relationship', models.CharField(blank=True, default='', max_length=100)),
                ('identification_number', models.CharField(blank=True, default='', max_length=100)),
                ('signature_specimen', models.ImageField(blank=True, null=True, upload_to='users/signatures/')),
                ('can_deposit', models.BooleanField(default=True)),
                ('can_withdraw', models.BooleanField(default=False)),
                ('can_transfer', models.BooleanField(default=False)),
                ('requires_joint_signature', models.BooleanField(default=False)),
                ('transaction_limit', models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('account_owner', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='account_signatories', to='accounts.user')),
            ],
            options={'ordering': ['-is_active', 'full_name']},
        ),
    ]
