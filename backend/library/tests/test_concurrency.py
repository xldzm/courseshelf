import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections, connections
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from library.demo_pdf import make_pdf
from library.models import Bookmark, Course, Invitation, Rating
from library.services import create_resource, issue_invitation
from library.worker import claim_job


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.override = override_settings(MEDIA_ROOT=Path(self.directory.name))
        self.override.enable()
        self.addCleanup(self.override.disable)
        cache.clear()
        User = get_user_model()
        self.alice = User.objects.create_user(username='alice')
        self.bob = User.objects.create_user(username='bob')
        self.course = Course.objects.create(code='DEMO-DB', name='Test')
        self.resource = create_resource(self.alice, {'title': 'Concurrent test', 'course_id': self.course.pk, 'visibility': 'public'}, SimpleUploadedFile('test.pdf', make_pdf(['Concurrency test'])))

    def run_concurrently(self, operation):
        barrier = Barrier(2)

        def invoke(index):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return operation(index)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(invoke, range(2)))

    def test_concurrent_ratings_and_bookmarks_are_unique(self):
        def operation(index):
            client = APIClient()
            client.force_authenticate(self.bob)
            rated = client.put(f'/api/resources/{self.resource.pk}/rating/', {'score': 4 + index}, format='json')
            saved = client.put(f'/api/resources/{self.resource.pk}/bookmark/')
            return rated.status_code, saved.status_code

        self.assertEqual(self.run_concurrently(operation), [(204, 204), (204, 204)])
        self.assertEqual(Rating.objects.count(), 1)
        self.assertEqual(Bookmark.objects.count(), 1)

    def test_concurrent_invitation_redemption_creates_one_user(self):
        invitation, token = issue_invitation(self.alice)

        def operation(index):
            return APIClient().post('/api/register/', {'username': f'student_{index}', 'password': 'Reliable-test-password!', 'invitation': token}, format='json').status_code

        self.assertEqual(sorted(self.run_concurrently(operation)), [201, 400])
        self.assertEqual(get_user_model().objects.filter(username__startswith='student_').count(), 1)
        invitation.refresh_from_db()
        self.assertIsNotNone(invitation.used_by_id)

    def test_parallel_workers_do_not_claim_the_same_task(self):
        claims = self.run_concurrently(lambda index: claim_job())
        self.assertEqual(sum(claim is not None for claim in claims), 1)

    def test_revocation_and_rating_share_a_lock_boundary(self):
        def operation(index):
            client = APIClient()
            if index == 0:
                client.force_authenticate(self.alice)
                return client.patch(f'/api/resources/{self.resource.pk}/', {'visibility': 'private'}, format='json').status_code
            client.force_authenticate(self.bob)
            return client.put(f'/api/resources/{self.resource.pk}/rating/', {'score': 5}, format='json').status_code

        results = self.run_concurrently(operation)
        self.assertEqual(results[0], 200)
        self.assertIn(results[1], [204, 404])
        client = APIClient()
        client.force_authenticate(self.bob)
        self.assertEqual(client.put(f'/api/resources/{self.resource.pk}/rating/', {'score': 4}, format='json').status_code, 404)
        self.assertLessEqual(Rating.objects.count(), 1)

    def test_expired_and_revoked_invitations_are_rejected(self):
        for revoked in [False, True]:
            invitation, token = issue_invitation(self.alice)
            if revoked:
                Invitation.objects.filter(pk=invitation.pk).update(revoked_at=timezone.now())
            else:
                Invitation.objects.filter(pk=invitation.pk).update(created_at=timezone.now() - timedelta(days=2), expires_at=timezone.now() - timedelta(days=1))
            result = APIClient().post('/api/register/', {'username': 'new_user', 'password': 'Reliable-test-password!', 'invitation': token}, format='json')
            self.assertEqual(result.status_code, 400)
