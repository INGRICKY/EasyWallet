from django.core.management.base import BaseCommand
from accounts.models import Profile, ProfileType, User


class Command(BaseCommand):
    help = 'Create missing profiles for users and fix superuser profiles'

    def handle(self, *args, **options):
        users_without_profiles = User.objects.filter(profile__isnull=True)
        count_created = 0
        count_updated = 0
        
        for user in users_without_profiles:
            # Determine correct profile type
            if user.is_superuser:
                profile_type = ProfileType.SUPERADMIN
            elif user.is_staff:
                profile_type = ProfileType.ADMIN
            else:
                profile_type = ProfileType.USER
            
            Profile.objects.create(user=user, type=profile_type)
            count_created += 1
            self.stdout.write(f'Created profile for {user.email} ({profile_type})')
        
        # Fix existing profiles for superusers/staff that have wrong type
        superusers = User.objects.filter(is_superuser=True)
        for user in superusers:
            profile = getattr(user, 'profile', None)
            if profile and profile.type != ProfileType.SUPERADMIN:
                profile.type = ProfileType.SUPERADMIN
                profile.save(update_fields=["type"])
                count_updated += 1
                self.stdout.write(f'Updated profile for superuser {user.email} to SUPERADMIN')
        
        staff_users = User.objects.filter(is_staff=True, is_superuser=False)
        for user in staff_users:
            profile = getattr(user, 'profile', None)
            if profile and profile.type not in [ProfileType.ADMIN, ProfileType.SUPERADMIN]:
                profile.type = ProfileType.ADMIN
                profile.save(update_fields=["type"])
                count_updated += 1
                self.stdout.write(f'Updated profile for staff {user.email} to ADMIN')
        
        self.stdout.write(self.style.SUCCESS(f'Created {count_created} profiles, updated {count_updated} profiles'))