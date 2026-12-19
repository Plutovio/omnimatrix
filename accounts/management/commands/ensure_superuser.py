import os
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from accounts.models import MemberProfile


class Command(BaseCommand):
    help = (
        'Idempotently create or update a super_admin user from environment variables '
        '(DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_EMAIL, DJANGO_SUPERUSER_PASSWORD). '
        'Does nothing if required variables are unset.'
    )

    def handle(self, *args, **options):
        username = (os.environ.get('DJANGO_SUPERUSER_USERNAME') or '').strip()
        password = os.environ.get('DJANGO_SUPERUSER_PASSWORD') or ''
        email = (os.environ.get('DJANGO_SUPERUSER_EMAIL') or f'{username}@omnimatrix.club').strip()

        if not username or not password:
            self.stdout.write('ensure_superuser: DJANGO_SUPERUSER_USERNAME/PASSWORD not set; skipping.')
            return

        user, created = User.objects.get_or_create(
            username=username,
            defaults={'email': email},
        )
        user.email = email
        user.is_superuser = True
        user.is_staff = True
        user.is_active = True
        user.set_password(password)
        user.save()

        MemberProfile.objects.update_or_create(
            user=user,
            defaults={
                'role': 'super_admin',
                'is_active': True,
                'must_change_password': False,
            },
        )
        action = 'Created' if created else 'Updated'
        self.stdout.write(self.style.SUCCESS(f'ensure_superuser: {action} super_admin user "{username}".'))
