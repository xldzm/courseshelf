import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from library.demo_pdf import make_pdf
from library.indexing import refresh_index
from library.models import Bookmark, Course, Rating, Resource, ResourceMember, ResourceTag, SearchIndex, Tag
from library.services import create_resource, issue_invitation, storage_path


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class LibraryTestCase(TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.settings_override = override_settings(MEDIA_ROOT=Path(self.directory.name))
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        cache.clear()
        User = get_user_model()
        self.alice = User.objects.create_user(username='alice', password='Reliable-test-password!')
        self.bob = User.objects.create_user(username='bob', password='Reliable-test-password!')
        self.admin_user = User.objects.create_superuser(username='admin', password='Reliable-test-password!')
        self.course = Course.objects.create(code='DEMO-DB', name='Database Systems')
        self.client = APIClient()
        self.client.force_authenticate(self.alice)

    def upload(self, title='Database notes', visibility='private', tags=None, variant=''):
        lines = ['Original test PDF.', f'Transactions protect consistent database updates.{variant}']
        return self.client.post('/api/resources/', {'title': title, 'course_id': self.course.pk, 'visibility': visibility, 'tags': json.dumps(tags or ['database']), 'file': SimpleUploadedFile('notes.pdf', make_pdf(lines), content_type='application/pdf')}, format='multipart')

    def create(self, **kwargs):
        response = self.upload(**kwargs)
        self.assertEqual(response.status_code, 201, response.data)
        return Resource.objects.get(pk=response.data['id'])


class LibraryAPITests(LibraryTestCase):
    def test_member_search_returns_active_matching_members(self):
        response = self.client.get('/api/users/search/', {'q': 'bo'})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data, [{
            'id': self.bob.pk,
            'username': 'bob',
            'display_name': '',
            'avatar_url': None,
        }])

    def test_text_resource_creation_and_content_permissions(self):
        response = self.client.post('/api/resources/text/', {'filename': 'config.json', 'content': '{"enabled": true}', 'folder_id': None}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        resource = Resource.objects.get(pk=response.data['id'])
        self.assertEqual(resource.attachment.file_kind, 'text')
        self.assertEqual(resource.attachment.file_extension, '.json')
        self.assertEqual(resource.attachment.syntax_language, 'json')
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/content/').data['content'], '{"enabled": true}')
        self.assertEqual(self.client.put(f'/api/resources/{resource.pk}/content/', {'content': ''}, format='json').status_code, 200)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/content/').status_code, 404)

    def test_empty_text_resource_is_allowed_but_empty_upload_is_rejected(self):
        response = self.client.post('/api/resources/text/', {'filename': 'empty.py', 'content': ''}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['size_bytes'], 0)
        self.assertEqual(self.client.post('/api/resources/', {'file': SimpleUploadedFile('empty.txt', b'')}, format='multipart').status_code, 400)

    def test_restricted_membership_grants_and_revokes_access(self):
        resource = self.create(visibility='restricted')
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/').status_code, 404)
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.put(f'/api/resources/{resource.pk}/members/', {'user_ids': [self.bob.pk]}, format='json').status_code, 200)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/').status_code, 200)
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/comments/').status_code, 200)
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.delete(f'/api/resources/{resource.pk}/members/{self.bob.pk}/').status_code, 204)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/').status_code, 404)
    def test_upload_creates_complete_private_resource(self):
        resource = self.create()
        self.assertEqual(resource.visibility, 'private')
        self.assertTrue(storage_path(resource.attachment.storage_key).exists())
        self.assertEqual(resource.extraction_job.status, 'queued')
        self.assertIsNotNone(resource.search_index.search_en_vector)
        self.assertEqual(resource.tags.count(), 1)

    def test_duplicate_upload_is_rejected_with_conflict(self):
        resource = self.create(title='Original notes')
        response = self.upload(title='Second copy')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['detail'], 'You already uploaded this file as "Original notes".')
        self.assertEqual(Resource.objects.count(), 1)
        self.assertEqual(self.client.post('/api/resources/text/', {'filename': 'draft.md', 'content': '# Shared body', 'title': 'First draft'}, format='json').status_code, 201)
        conflict = self.client.post('/api/resources/text/', {'filename': 'copy.txt', 'content': '# Shared body'}, format='json')
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.data['detail'], 'You already uploaded this file as "First draft".')
        for _ in range(2):
            self.assertEqual(self.client.post('/api/resources/text/', {'filename': 'empty.md', 'content': ''}, format='json').status_code, 201)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.upload().status_code, 201)
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.delete(f'/api/resources/{resource.pk}/').status_code, 204)
        self.assertEqual(self.upload().status_code, 201)

    def test_owner_download_and_cache_policy(self):
        resource = self.create()
        response = self.client.get(f'/api/resources/{resource.pk}/download/')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b''.join(response.streaming_content).startswith(b'%PDF-'))
        self.assertIn('attachment', response['Content-Disposition'])
        self.assertIn('no-store', response['Cache-Control'])
        self.assertIn('sandbox', response['Content-Security-Policy'])

    def test_private_resource_hidden_from_all_read_paths(self):
        resource = self.create(title='Hidden-kiwifruit', tags=['secret-label'])
        refresh_index(resource, body='Private searchable sentinel quantum-nectarine')
        self.client.force_authenticate(self.bob)
        for suffix in ['', 'download/', 'comments/']:
            self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/{suffix}').status_code, 404)
        for query in ['Hidden-kiwifruit', 'quantum-nectarine', '']:
            response = self.client.get('/api/resources/', {'q': query})
            self.assertEqual(response.data['count'], 0)
        self.assertNotIn('secret-label', self.client.get('/api/tags/').data)

    def test_anonymous_cannot_read_files_or_courses(self):
        resource = self.create(visibility='public')
        self.client.force_authenticate(None)
        for path in ['/api/resources/', '/api/courses/', f'/api/resources/{resource.pk}/download/']:
            self.assertEqual(self.client.get(path).status_code, 403)

    def test_revocation_redacts_bookmark_and_restores_when_public(self):
        resource = self.create(visibility='public')
        self.client.force_authenticate(self.bob)
        self.client.put(f'/api/resources/{resource.pk}/bookmark/')
        self.client.put(f'/api/resources/{resource.pk}/rating/', {'score': 5}, format='json')
        self.client.post(f'/api/resources/{resource.pk}/comments/', {'body': 'Useful notes'}, format='json')
        self.client.force_authenticate(self.alice)
        self.client.patch(f'/api/resources/{resource.pk}/', {'visibility': 'private'}, format='json')
        self.client.force_authenticate(self.bob)
        hidden = self.client.get('/api/bookmarks/').data['results'][0]
        self.assertEqual(set(hidden), {'id', 'available'})
        self.assertFalse(hidden['available'])
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/comments/').status_code, 404)
        self.assertEqual(self.client.put(f'/api/resources/{resource.pk}/rating/', {'score': 4}, format='json').status_code, 404)
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/comments/').data['count'], 1)
        self.client.patch(f'/api/resources/{resource.pk}/', {'visibility': 'public'}, format='json')
        self.client.force_authenticate(self.bob)
        self.assertTrue(self.client.get('/api/bookmarks/').data['results'][0]['available'])

    def test_delete_keeps_anonymous_bookmark_and_cleans_file(self):
        resource = self.create(visibility='public')
        target = storage_path(resource.attachment.storage_key)
        Bookmark.objects.create(user=self.bob, resource=resource)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(f'/api/resources/{resource.pk}/').status_code, 204)
        self.assertFalse(target.exists())
        self.assertFalse(SearchIndex.objects.exists())
        self.assertIsNone(Bookmark.objects.get(user=self.bob).resource_id)
        self.client.force_authenticate(self.bob)
        identifier = self.client.get('/api/bookmarks/').data['results'][0]['id']
        self.assertEqual(self.client.delete(f'/api/bookmarks/{identifier}/').status_code, 204)

    def test_saved_search_filters_and_sorting_respect_revoked_access(self):
        shared = self.create(title='Aardvark shared', visibility='public', tags=['public-marker'], variant='a')
        revoked = self.create(title='Zebra private', visibility='public', tags=['secret-marker'], variant='b')
        refresh_index(shared, body='Visible sentinel database 数据库事务')
        refresh_index(revoked, body='Hidden sentinel zebra')
        for resource in [shared, revoked]:
            Bookmark.objects.create(user=self.bob, resource=resource)
        Rating.objects.create(user=self.bob, resource=shared, score=5)
        self.client.patch(f'/api/resources/{revoked.pk}/', {'visibility': 'private'}, format='json')
        self.client.force_authenticate(self.bob)
        for query in [{'q': 'zebra'}, {'tag': 'secret-marker'}, {'q': 'zebra', 'sort': 'rating'}]:
            self.assertEqual(self.client.get('/api/bookmarks/', query).data['count'], 0)
        for query in [{'q': 'database 数据库'}, {'tag': 'public-marker'}, {'q': 'sentinel', 'sort': 'relevance'}]:
            response = self.client.get('/api/bookmarks/', query)
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data['count'], 1)
            self.assertEqual(response.data['results'][0]['resource']['id'], str(shared.pk))
        for ordering in ['title', 'newest', 'rating']:
            response = self.client.get('/api/bookmarks/', {'sort': ordering})
            self.assertEqual(response.data['count'], 2)
            self.assertTrue(response.data['results'][0]['available'])
            self.assertEqual(set(response.data['results'][1]), {'id', 'available'})
        self.assertEqual(self.client.get('/api/bookmarks/', {'sort': 'invalid'}).status_code, 400)

    def test_rating_bounds_self_rating_and_idempotence(self):
        resource = self.create(visibility='public')
        path = f'/api/resources/{resource.pk}/rating/'
        self.assertEqual(self.client.put(path, {'score': 5}, format='json').status_code, 403)
        self.client.force_authenticate(self.bob)
        for score in [0, 6, 1.5, True, '5']:
            self.assertEqual(self.client.put(path, {'score': score}, format='json').status_code, 400)
        self.assertEqual(self.client.put(path, {'score': 4}, format='json').status_code, 204)
        self.assertEqual(self.client.put(path, {'score': 5}, format='json').status_code, 204)
        self.assertEqual(Rating.objects.count(), 1)
        for body in ['First thought', 'Second thought']:
            self.client.post(f'/api/resources/{resource.pk}/comments/', {'body': body}, format='json')
        output = self.client.get(f'/api/resources/{resource.pk}/').data
        self.assertEqual(output['rating_count'], 1)
        self.assertEqual(output['average_rating'], 5)

    def test_database_constraints_reject_duplicate_and_bad_score(self):
        resource = self.create()
        tag = resource.tags.first()
        with self.assertRaises(IntegrityError), transaction.atomic():
            ResourceTag.objects.create(resource=resource, tag=tag)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Rating.objects.create(user=self.bob, resource=resource, score=6)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Tag.objects.create(name='Not canonical')

    def test_comments_are_owned_and_plain_text(self):
        resource = self.create(visibility='public')
        self.client.force_authenticate(self.bob)
        response = self.client.post(f'/api/resources/{resource.pk}/comments/', {'body': '<script>bad()</script>'}, format='json')
        self.assertEqual(response.status_code, 201)
        identifier = response.data['id']
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.delete(f'/api/resources/{resource.pk}/comments/{identifier}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/comments/').data['results'][0]['body'], '<script>bad()</script>')

    def test_non_owner_cannot_edit_and_protected_fields_rejected(self):
        resource = self.create(visibility='public')
        self.assertEqual(self.client.patch(f'/api/resources/{resource.pk}/', {'is_blocked': False}, format='json').status_code, 400)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.patch(f'/api/resources/{resource.pk}/', {'title': 'Stolen'}, format='json').status_code, 403)
        self.assertEqual(self.client.delete(f'/api/resources/{resource.pk}/').status_code, 403)

    def test_blocked_resources_are_not_shared(self):
        resource = self.create(visibility='public')
        resource.is_blocked = True
        resource.save()
        self.assertEqual(self.client.get('/api/resources/').data['count'], 0)
        self.assertEqual(self.client.get('/api/resources/', {'scope': 'mine'}).data['count'], 1)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get(f'/api/resources/{resource.pk}/').status_code, 404)

    def test_metadata_and_english_chinese_mixed_body_search(self):
        resource = self.create(title='Original study notes', visibility='public')
        refresh_index(resource, body='Transaction isolation improves consistency. 数据库事务支持原子性。資料庫索引。')
        for query in ['transaction', '数据库', '資料庫', 'transaction 数据库']:
            response = self.client.get('/api/resources/', {'q': query})
            self.assertEqual(response.status_code, 200, response.data)
            self.assertEqual(response.data['count'], 1, query)
        self.assertEqual(self.client.get('/api/resources/', {'q': 'banana 数据库'}).data['count'], 0)
        self.client.patch(f'/api/resources/{resource.pk}/', {'title': 'New heading'}, format='json')
        self.assertEqual(self.client.get('/api/resources/', {'q': 'original'}).data['count'], 0)
        self.assertEqual(self.client.get('/api/resources/', {'q': 'transaction'}).data['count'], 1)

    def test_invalid_queries_do_not_return_all_resources(self):
        self.create(visibility='public')
        for query in ['the and', '!!!', 'word ' * 100]:
            self.assertEqual(self.client.get('/api/resources/', {'q': query}).status_code, 400)
        self.assertEqual(self.client.get('/api/resources/', {'course': 'not-an-id'}).status_code, 400)
        self.assertEqual(self.client.get('/api/resources/', {'q': '   '}).data['count'], 1)

    def test_upload_validation_and_rollback_cleanup(self):
        for name, content in [('notes.txt', b'%PDF-1.4'), ('fake.pdf', b'not a PDF'), ('empty.pdf', b'')]:
            response = self.client.post('/api/resources/', {'title': 'Bad', 'course_id': self.course.pk, 'file': SimpleUploadedFile(name, content)}, format='multipart')
            self.assertEqual(response.status_code, 400)
        with override_settings(MAX_PDF_BYTES=5):
            self.assertEqual(self.upload().status_code, 400)
        with patch('library.services.refresh_index', side_effect=RuntimeError('test failure')):
            with self.assertRaises(RuntimeError):
                create_resource(self.alice, {'title': 'Rollback', 'course_id': self.course.pk}, SimpleUploadedFile('test.pdf', make_pdf(['Test'])))
        self.assertEqual(Resource.objects.count(), 0)
        self.assertEqual(list((Path(self.directory.name) / 'files').glob('*')), [])

    def test_registration_single_use_and_csrf(self):
        invitation, token = issue_invitation(self.admin_user)
        client = APIClient(enforce_csrf_checks=True)
        body = {'username': 'new_student', 'password': 'Reliable-test-password!', 'invitation': token}
        self.assertEqual(client.post('/api/register/', body, format='json').status_code, 403)
        csrf = client.get('/api/session/').data['csrf_token']
        response = client.post('/api/register/', body, format='json', HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 201, response.data)
        invitation.refresh_from_db()
        self.assertIsNotNone(invitation.used_at)
        other = APIClient(enforce_csrf_checks=True)
        csrf = other.get('/api/session/').data['csrf_token']
        body['username'] = 'another_student'
        self.assertEqual(other.post('/api/register/', body, format='json', HTTP_X_CSRFTOKEN=csrf).status_code, 400)

    def test_login_csrf_and_logout(self):
        client = APIClient(enforce_csrf_checks=True)
        credentials = {'username': 'alice', 'password': 'Reliable-test-password!'}
        self.assertEqual(client.post('/api/login/', credentials, format='json').status_code, 403)
        csrf = client.get('/api/session/').data['csrf_token']
        logged_in = client.post('/api/login/', credentials, format='json', HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(logged_in.status_code, 200)
        csrf = logged_in.data['csrf_token']
        self.assertEqual(client.post('/api/logout/', HTTP_X_CSRFTOKEN=csrf).status_code, 204)
        self.assertIsNone(client.get('/api/session/').data['user'])

    @override_settings(CSRF_TRUSTED_ORIGINS=['http://127.0.0.1:5173'])
    def test_development_proxy_origin_requires_valid_csrf_token(self):
        client = APIClient(enforce_csrf_checks=True)
        csrf = client.get('/api/session/').data['csrf_token']
        credentials = {'username': 'alice', 'password': 'Reliable-test-password!'}
        response = client.post('/api/login/', credentials, format='json', HTTP_ORIGIN='http://127.0.0.1:5173', HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(response.status_code, 200)
        response = client.post('/api/login/', credentials, format='json', HTTP_ORIGIN='https://untrusted.example', HTTP_X_CSRFTOKEN=response.data['csrf_token'])
        self.assertEqual(response.status_code, 403)
