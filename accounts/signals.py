from django.db.models.signals import post_save
from django.dispatch import receiver

from agent.models import AgentInfo

from .models import Profile, ProfileType, User


@receiver(post_save, sender=User)
def ensure_user_profile(sender, instance, created, **kwargs):
    Profile.objects.get_or_create(
        user=instance,
        defaults={"type": ProfileType.USER},
    )


@receiver(post_save, sender=User)
def sync_agent_info_proof(sender, instance, **kwargs):
    if not instance.id_document_photo:
        return

    agent_info, created = AgentInfo.objects.get_or_create(user=instance)
    if agent_info.proof != instance.id_document_photo:
        agent_info.proof = instance.id_document_photo
        agent_info.save(update_fields=['proof'])
