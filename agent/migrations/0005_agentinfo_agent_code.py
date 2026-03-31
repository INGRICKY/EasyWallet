from django.db import migrations, models


def populate_agent_codes(apps, schema_editor):
    AgentInfo = apps.get_model('agent', 'AgentInfo')
    for agent_info in AgentInfo.objects.all():
        if not agent_info.agent_code and agent_info.user_id:
            agent_info.agent_code = f"AGT-{agent_info.user_id:06d}"
            agent_info.save(update_fields=['agent_code'])


class Migration(migrations.Migration):

    dependencies = [
        ('agent', '0004_alter_agentinfo_proof'),
    ]

    operations = [
        migrations.AddField(
            model_name='agentinfo',
            name='agent_code',
            field=models.CharField(blank=True, max_length=20, null=True, unique=True),
        ),
        migrations.RunPython(populate_agent_codes, migrations.RunPython.noop),
    ]
