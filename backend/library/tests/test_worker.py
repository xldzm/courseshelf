import uuid
from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from pypdf import PdfWriter

from library.models import ExtractionJob, Resource
from library.services import create_resource, delete_resource, update_resource
from library.worker import claim_job, finish_job, parse_job, process_one

from .test_api import LibraryTestCase


class WorkerTests(LibraryTestCase):
    def test_real_pdf_extraction_and_search(self):
        resource = self.create(visibility='public')
        self.assertTrue(process_one())
        resource.refresh_from_db()
        self.assertEqual(resource.extraction_job.status, 'ready')
        self.assertIn('Transactions', resource.search_index.extracted_text)
        self.assertEqual(self.client.get('/api/resources/', {'q': 'transactions'}).data['count'], 1)

    def test_empty_and_encrypted_pdf_metadata_only(self):
        for encrypted in [False, True]:
            writer = PdfWriter()
            writer.add_blank_page(width=100, height=100)
            if encrypted:
                writer.encrypt('test-password')
            destination = BytesIO()
            writer.write(destination)
            resource = create_resource(self.alice, {'title': 'Scan', 'course_id': self.course.pk}, SimpleUploadedFile('scan.pdf', destination.getvalue()))
            process_one()
            resource.refresh_from_db()
            self.assertEqual(resource.extraction_job.status, 'unavailable')
            self.assertEqual(resource.extraction_job.error_code, 'encrypted' if encrypted else 'no_text')

    def test_expired_claim_cannot_overwrite_new_claim(self):
        resource = self.create()
        old = claim_job()
        ExtractionJob.objects.filter(pk=old.pk).update(lease_expires_at=timezone.now() - timedelta(seconds=1))
        current = claim_job()
        self.assertNotEqual(old.lease_token, current.lease_token)
        self.assertFalse(finish_job(old, {'text': 'stale result'}))
        self.assertTrue(finish_job(current, {'text': 'current result'}))
        resource.refresh_from_db()
        self.assertEqual(resource.search_index.extracted_text, 'current result')

    def test_attempt_limit_recovers_to_terminal_failure(self):
        resource = self.create()
        ExtractionJob.objects.filter(resource=resource).update(status='processing', attempts=3, lease_token=uuid.uuid4(), lease_expires_at=timezone.now() - timedelta(seconds=1))
        self.assertIsNone(claim_job())
        resource.refresh_from_db()
        self.assertEqual(resource.extraction_job.status, 'failed')
        self.assertEqual(resource.extraction_job.error_code, 'retry_exhausted')

    def test_metadata_edit_during_processing_uses_latest_title(self):
        resource = self.create(title='Oldtitle', visibility='public')
        claim = claim_job()
        update_resource(resource, {'title': 'Newtitle'})
        finish_job(claim, {'text': 'Original body'})
        self.assertEqual(self.client.get('/api/resources/', {'q': 'newtitle'}).data['count'], 1)
        self.assertEqual(self.client.get('/api/resources/', {'q': 'oldtitle'}).data['count'], 0)

    def test_deleted_resource_is_not_resurrected(self):
        resource = self.create()
        claim = claim_job()
        delete_resource(resource)
        self.assertFalse(finish_job(claim, {'text': 'Late result'}))
        self.assertEqual(Resource.objects.count(), 0)

    def test_corrupt_pdf_does_not_become_ready(self):
        resource = create_resource(self.alice, {'title': 'Broken', 'course_id': self.course.pk}, SimpleUploadedFile('broken.pdf', b'%PDF-1.4 broken'))
        claim = claim_job()
        result = parse_job(claim)
        self.assertIn('error', result)
        finish_job(claim, result)
        resource.refresh_from_db()
        self.assertEqual(resource.extraction_job.status, 'failed')
