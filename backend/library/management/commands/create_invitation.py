from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from library.services import issue_invitation


class Command(BaseCommand):
    help = 'Create one single-use invitation. Treat the printed token as a secret.'

    def add_arguments(self, parser):
        parser.add_argument('admin_username')

    def handle(self, *args, **options):
        user = get_user_model().objects.filter(username=options['admin_username'], is_active=True, is_staff=True).first()
        if user is None or not user.has_perm('library.add_invitation'):
            raise CommandError('An active administrator with invitation permission is required.')
        invitation, token = issue_invitation(user)
        self.stdout.write(f'Invitation: {token}\nExpires: {invitation.expires_at.isoformat()}')
