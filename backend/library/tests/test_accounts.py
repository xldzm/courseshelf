from io import BytesIO
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from PIL import Image

from library.models import Profile
from library.services import issue_invitation


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AccountTests(TestCase):
    def setUp(self):
        cache.clear()
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.settings_override = override_settings(MEDIA_ROOT=Path(self.directory.name))
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.password = 'Original-reliable-password-123!'
        self.user = get_user_model().objects.create_user(username='profile_student', password=self.password)
        self.other = get_user_model().objects.create_user(username='other_student', password=self.password)
        self.client = APIClient()
        self.client.force_login(self.user)

    def test_existing_account_without_profile_has_safe_defaults(self):
        response = self.client.get('/api/profile/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['display_name'], '')
        self.assertEqual(response.data['avatar_color'], 'sage')
        self.assertEqual(response.data['username'], self.user.username)
        self.assertFalse(Profile.objects.filter(user=self.user).exists())
        self.assertEqual(self.client.get('/api/session/').data['user'], response.data)

    def test_update_own_profile_persists_without_touching_other_user(self):
        values = {'display_name': '  林同学  ', 'bio': 'Studying 数据库', 'avatar_color': 'blue'}
        response = self.client.patch('/api/profile/', values, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['display_name'], '林同学')
        self.assertEqual(response.data['bio'], values['bio'])
        self.assertEqual(self.client.get('/api/session/').data['user']['avatar_color'], 'blue')
        self.assertFalse(Profile.objects.filter(user=self.other).exists())
        self.client.patch('/api/profile/', {'bio': ''}, format='json')
        self.assertEqual(Profile.objects.filter(user=self.user).count(), 1)
        self.assertEqual(Profile.objects.get(user=self.user).display_name, '林同学')

    def test_profile_rejects_identity_role_and_password_changes(self):
        for field, value in [('user', self.other.pk), ('id', self.other.pk), ('username', 'changed'), ('is_staff', True), ('is_superuser', True), ('password', 'new-pass'), ('email', 'email@example.com')]:
            with self.subTest(field=field):
                response = self.client.patch('/api/profile/', {field: value}, format='json')
                self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)
        self.assertTrue(self.user.check_password(self.password))

    def test_profile_limits_and_color_allowlist(self):
        for values in [{'display_name': 'a' * 61}, {'bio': 'a' * 501}, {'avatar_color': 'external-url'}, {'display_name': None}]:
            self.assertEqual(self.client.patch('/api/profile/', values, format='json').status_code, 400)
        self.assertEqual(self.client.patch('/api/profile/', {'display_name': '', 'bio': ''}, format='json').status_code, 200)

    def test_avatar_upload_replace_and_delete(self):
        output = BytesIO()
        Image.new('RGB', (600, 300), 'navy').save(output, format='PNG')
        response = self.client.put('/api/profile/avatar/', {'file': SimpleUploadedFile('photo.png', output.getvalue(), content_type='image/png')}, format='multipart')
        self.assertEqual(response.status_code, 200, response.data)
        profile = Profile.objects.get(user=self.user)
        self.assertEqual(profile.avatar_media_type, 'image/webp')
        self.assertLessEqual(profile.avatar_size, 2 * 1024 * 1024)
        self.assertTrue(profile.avatar_key.endswith('.webp'))
        avatar_response = self.client.get('/api/profile/avatar/')
        self.assertEqual(avatar_response.status_code, 200)
        b''.join(avatar_response.streaming_content)
        old_key = profile.avatar_key
        output = BytesIO()
        Image.new('RGB', (32, 32), 'white').save(output, format='WEBP')
        self.assertEqual(self.client.put('/api/profile/avatar/', {'file': SimpleUploadedFile('photo.webp', output.getvalue(), content_type='image/webp')}, format='multipart').status_code, 200)
        profile.refresh_from_db()
        self.assertNotEqual(profile.avatar_key, old_key)
        self.assertEqual(self.client.delete('/api/profile/avatar/').status_code, 200)
        self.assertFalse(Profile.objects.get(user=self.user).avatar_key)

    def test_avatar_rejects_invalid_image_and_mime(self):
        self.assertEqual(self.client.put('/api/profile/avatar/', {'file': SimpleUploadedFile('photo.png', b'not-an-image', content_type='image/png')}, format='multipart').status_code, 400)
        output = BytesIO()
        Image.new('RGB', (4, 4), 'white').save(output, format='PNG')
        self.assertEqual(self.client.put('/api/profile/avatar/', {'file': SimpleUploadedFile('photo.png', output.getvalue(), content_type='application/pdf')}, format='multipart').status_code, 200)

    def test_profile_and_password_require_authentication(self):
        anonymous = APIClient()
        self.assertEqual(anonymous.get('/api/profile/').status_code, 403)
        self.assertEqual(anonymous.patch('/api/profile/', {'display_name': 'a'}, format='json').status_code, 403)
        self.assertEqual(anonymous.post('/api/password/', {}, format='json').status_code, 403)

    def test_profile_cannot_be_read_by_arbitrary_user_id(self):
        Profile.objects.create(user=self.other, bio='Private bio sentinel')
        self.assertEqual(self.client.get(f'/api/profile/{self.other.pk}/').status_code, 404)
        self.assertNotIn('Private bio sentinel', str(self.client.get('/api/profile/').data))

    def test_password_requires_current_password_and_strength(self):
        for values in [
            {'current_password': 'wrong', 'new_password': 'Changed-reliable-password-456!'},
            {'current_password': self.password, 'new_password': '123'},
            {'current_password': self.password, 'new_password': self.password},
            {'current_password': self.password, 'new_password': '123456789012'},
        ]:
            response = self.client.post('/api/password/', values, format='json')
            self.assertEqual(response.status_code, 400, response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.password))

    def test_password_change_keeps_this_session_and_revokes_other_sessions(self):
        other_session = APIClient()
        other_session.force_login(self.user)
        new_password = 'Changed-reliable-password-456!'
        response = self.client.post('/api/password/', {'current_password': self.password, 'new_password': new_password}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.client.get('/api/session/').data['user']['id'], self.user.pk)
        self.assertIsNone(other_session.get('/api/session/').data['user'])
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_password))
        anonymous = APIClient()
        self.assertEqual(anonymous.post('/api/login/', {'username': self.user.username, 'password': self.password}, format='json').status_code, 400)
        self.assertEqual(anonymous.post('/api/login/', {'username': self.user.username, 'password': new_password}, format='json').status_code, 200)

    def test_profile_and_password_require_csrf(self):
        guarded = APIClient(enforce_csrf_checks=True)
        guarded.force_login(self.user)
        self.assertEqual(guarded.patch('/api/profile/', {'bio': 'change'}, format='json').status_code, 403)
        self.assertEqual(guarded.post('/api/password/', {'current_password': self.password, 'new_password': 'Changed-reliable-password-456!'}, format='json').status_code, 403)
        token = guarded.get('/api/session/').data['csrf_token']
        self.assertEqual(guarded.patch('/api/profile/', {'bio': 'Allowed'}, format='json', HTTP_X_CSRFTOKEN=token).status_code, 200)

    def test_registration_creates_profile_and_redeems_invitation(self):
        invitation, token = issue_invitation(self.user)
        anonymous = APIClient()
        response = anonymous.post('/api/register/', {'username': 'new_student', 'password': 'Entirely-unrelated-strong-pass!', 'invitation': token, 'display_name': 'New Student'}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        profile = Profile.objects.get(user__username='new_student')
        self.assertEqual(profile.display_name, 'New Student')
        invitation.refresh_from_db()
        self.assertEqual(invitation.used_by_id, profile.user_id)

    def test_invalid_profile_does_not_consume_invitation(self):
        invitation, token = issue_invitation(self.user)
        anonymous = APIClient()
        response = anonymous.post('/api/register/', {'username': 'new_student', 'password': 'Entirely-unrelated-strong-pass!', 'invitation': token, 'display_name': 'a' * 61}, format='json')
        self.assertEqual(response.status_code, 400)
        invitation.refresh_from_db()
        self.assertIsNone(invitation.used_at)
        self.assertFalse(get_user_model().objects.filter(username='new_student').exists())
