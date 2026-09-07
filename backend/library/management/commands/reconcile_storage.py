import hashlib
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from library.models import Attachment, Resource
from library.services import storage_path


class Command(BaseCommand):
    help = 'Read-only integrity audit by default. --delete-orphans removes only unreferenced PDFs older than 24 hours.'

    def add_arguments(self, parser):
        parser.add_argument('--delete-orphans', action='store_true')

    def handle(self, *args, **options):
        references = {row.storage_key: row for row in Attachment.objects.all()}
        problems = 0
        for key, row in references.items():
            target = storage_path(key)
            if not target.is_file():
                self.stderr.write(f'Missing attachment: {row.pk}')
                problems += 1
                continue
            with target.open('rb') as handle:
                checksum = hashlib.file_digest(handle, 'sha256').hexdigest()
            if checksum != row.sha256 or target.stat().st_size != row.size_bytes:
                self.stderr.write(f'Attachment integrity mismatch: {row.pk}')
                problems += 1
        for resource in Resource.objects.all().iterator():
            if not all(hasattr(resource, name) for name in ['attachment', 'search_index', 'extraction_job']):
                self.stderr.write(f'Missing one-to-one record: {resource.pk}')
                problems += 1
        cutoff = (timezone.now() - timedelta(hours=24)).timestamp()
        for target in (settings.MEDIA_ROOT / 'pdf').glob('*.pdf'):
            key = target.relative_to(settings.MEDIA_ROOT).as_posix()
            if key not in references and target.stat().st_mtime < cutoff:
                self.stdout.write(f'Orphan: {key}')
                if options['delete_orphans'] and not Attachment.objects.filter(storage_key=key).exists():
                    storage_path(key).unlink(missing_ok=True)
        if problems:
            raise CommandError(f'{problems} integrity issue(s) found.')
        self.stdout.write(self.style.SUCCESS('Referenced files and required child records are consistent.'))
