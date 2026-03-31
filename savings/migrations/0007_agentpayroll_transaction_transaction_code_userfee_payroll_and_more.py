from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('savings', '0006_planconfiguration_savingplans_admin_gain_percentage_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='AgentPayroll',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('activation_count', models.PositiveIntegerField(default=0)),
                ('amount', models.FloatField(default=0)),
                ('status', models.CharField(choices=[('GENERATED', 'Generated'), ('PAID', 'Paid')], default='GENERATED', max_length=20)),
                ('source_meta', models.JSONField(blank=True, default=dict)),
                ('auto_generated', models.BooleanField(default=True)),
                ('paid_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('admin_user', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='generated_agent_payrolls', to=settings.AUTH_USER_MODEL)),
                ('agent', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='payrolls', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at', '-pk'],
            },
        ),
        migrations.AddField(
            model_name='transaction',
            name='transaction_code',
            field=models.CharField(blank=True, max_length=32, null=True, unique=True),
        ),
        migrations.AddField(
            model_name='userfee',
            name='payroll',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='user_fees', to='savings.agentpayroll'),
        ),
    ]
