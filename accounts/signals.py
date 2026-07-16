from django.db.models.signals import post_save
from django.dispatch import receiver

from agent.models import AgentInfo

from .models import Profile, ProfileType, User


@receiver(post_save, sender=User)
def ensure_user_profile(sender, instance, created, **kwargs):
    # Determine the profile type based on user staff/superuser status
    if instance.is_superuser:
        profile_type = ProfileType.SUPERADMIN
    elif instance.is_staff:
        profile_type = ProfileType.ADMIN
    else:
        profile_type = ProfileType.USER
    
    profile, created = Profile.objects.get_or_create(
        user=instance,
        defaults={"type": profile_type},
    )
    
    # Staff/superuser flags can promote an account, but a regular user save must
    # not downgrade employees/agents back to USER.
    if not created and profile_type in {ProfileType.ADMIN, ProfileType.SUPERADMIN} and profile.type != profile_type:
        profile.type = profile_type
        profile.save(update_fields=["type"])


@receiver(post_save, sender=User)
def sync_agent_info_proof(sender, instance, **kwargs):
    if not instance.id_document_photo:
        return

    agent_info, created = AgentInfo.objects.get_or_create(user=instance)
    if agent_info.proof != instance.id_document_photo:
        agent_info.proof = instance.id_document_photo
        agent_info.save(update_fields=['proof'])
