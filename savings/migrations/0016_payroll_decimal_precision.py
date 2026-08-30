from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [('savings', '0015_transaction_risk_and_location_fields')]
    operations = [
        migrations.AlterField(model_name='agentpayroll', name='amount', field=models.DecimalField(decimal_places=2, default=0, max_digits=14)),
        migrations.AlterField(model_name='payrollentry', name='base_amount', field=models.DecimalField(decimal_places=2, default=0, max_digits=14)),
        migrations.AlterField(model_name='payrollentry', name='payroll_amount', field=models.DecimalField(decimal_places=2, default=0, max_digits=14)),
    ]
