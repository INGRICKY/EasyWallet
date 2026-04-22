from django.core.management.base import BaseCommand
from accounts.models import User, Profile, ProfileType


class Command(BaseCommand):
    help = 'Create missing profiles for users'

    def handle(self, *args, **options):
        users_without_profiles = User.objects.filter(profile__isnull=True)
        count = 0
        for user in users_without_profiles:
            Profile.objects.create(user=user, type=ProfileType.USER)
            count += 1
            self.stdout.write(f'Created profile for {user.email}')
        self.stdout.write(self.style.SUCCESS(f'Created {count} profiles'))