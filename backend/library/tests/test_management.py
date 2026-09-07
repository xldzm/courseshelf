from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.core.cache import cache
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from library.models import Comment, Folder, Invitation, Resource
from library.services import issue_invitation
from .test_api import LibraryTestCase
from . import test_concurrency


class ManagementTests(LibraryTestCase):
    def as_admin(self):
        self.client.force_authenticate(self.admin_user)

    def test_legacy_invitation_endpoint_cannot_bypass_capabilities_or_audit(self):
        self.alice.user_permissions.add(Permission.objects.get(content_type__app_label='library', codename='add_invitation'))
        self.client.force_authenticate(type(self.alice).objects.get(pk=self.alice.pk))
        self.assertEqual(self.client.post('/api/invitations/', {}, format='json').status_code, 403)
        self.as_admin()
        response = self.client.post('/api/invitations/', {}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(LogEntry.objects.count(), 1)
        self.assertNotIn(response.data['invitation'], str(list(LogEntry.objects.values())))

    def test_malformed_management_identifiers_return_not_found(self):
        self.as_admin()
        self.assertEqual(self.client.post('/api/manage/invitations/not-a-uuid/revoke/').status_code, 404)
        self.assertEqual(self.client.patch('/api/manage/users/not-an-integer/', {'is_active': False}, format='json').status_code, 404)
        self.assertEqual(self.client.patch('/api/manage/resources/not-a-uuid/', {'is_blocked': True}, format='json').status_code, 404)

    def test_student_and_staff_without_permissions_are_rejected(self):
        for is_staff in [False, True]:
            self.alice.is_staff = is_staff
            self.alice.save(update_fields=['is_staff'])
            self.client.force_authenticate(self.alice)
            for path in ['invitations', 'users', 'resources']:
                self.assertEqual(self.client.get(f'/api/manage/{path}/').status_code, 403)
            self.assertFalse(self.client.get('/api/session/').data['user']['capabilities']['manage_users'])

    def test_capabilities_follow_explicit_permissions(self):
        self.alice.is_staff = True
        self.alice.save(update_fields=['is_staff'])
        self.alice.user_permissions.add(*Permission.objects.filter(content_type__app_label='library', codename__in=['view_invitation', 'add_invitation', 'change_invitation']))
        self.client.force_authenticate(type(self.alice).objects.get(pk=self.alice.pk))
        response = self.client.get('/api/session/')
        self.assertTrue(response.data['user']['capabilities']['manage_invitations'])
        self.assertFalse(response.data['user']['capabilities']['moderate_content'])
        self.assertEqual(self.client.get('/api/manage/invitations/').status_code, 200)
        self.assertEqual(self.client.get('/api/manage/users/').status_code, 403)

    def test_invitation_secret_is_only_returned_at_creation_and_audit_is_safe(self):
        self.as_admin()
        response = self.client.post('/api/manage/invitations/', {}, format='json')
        self.assertEqual(response.status_code, 201)
        token = response.data['invitation']
        identifier = response.data['id']
        self.assertNotIn(token, str(self.client.get('/api/manage/invitations/').data))
        self.assertEqual(self.client.post(f'/api/manage/invitations/{identifier}/revoke/').status_code, 200)
        self.assertEqual(self.client.get('/api/manage/invitations/', {'status': 'revoked'}).data['count'], 1)
        self.assertNotIn(token, str(list(LogEntry.objects.values())))
        self.assertEqual(LogEntry.objects.count(), 2)

    def test_used_invitation_cannot_be_revoked(self):
        invitation, token = issue_invitation(self.admin_user)
        anonymous = APIClient()
        self.assertEqual(anonymous.post('/api/register/', {'username': 'invite_user', 'password': 'Reliable-password-beyond-123!', 'invitation': token}, format='json').status_code, 201)
        self.as_admin()
        self.assertEqual(self.client.post(f'/api/manage/invitations/{invitation.pk}/revoke/').status_code, 409)

    def test_disable_invalidates_sessions_and_enable_does_not_restore_them(self):
        student = APIClient()
        student.force_login(self.alice)
        self.as_admin()
        response = self.client.patch(f'/api/manage/users/{self.alice.pk}/', {'is_active': False}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(student.get('/api/resources/').status_code, 403)
        self.assertEqual(self.client.patch(f'/api/manage/users/{self.alice.pk}/', {'is_active': True}, format='json').status_code, 200)
        self.assertIsNone(student.get('/api/session/').data['user'])
        self.assertEqual(LogEntry.objects.count(), 2)

    def test_protected_accounts_and_unsafe_fields_are_rejected(self):
        self.as_admin()
        self.assertEqual(self.client.patch(f'/api/manage/users/{self.admin_user.pk}/', {'is_active': False}, format='json').status_code, 403)
        self.bob.is_staff = True
        self.bob.save(update_fields=['is_staff'])
        self.assertEqual(self.client.patch(f'/api/manage/users/{self.bob.pk}/', {'is_active': False}, format='json').status_code, 403)
        for values in [{'is_active': 'false'}, {'is_active': False, 'is_staff': True}, {'password': 'secret'}, {'is_superuser': True}]:
            self.assertEqual(self.client.patch(f'/api/manage/users/{self.alice.pk}/', values, format='json').status_code, 400)

    def test_content_moderation_excludes_private_and_includes_blocked_public(self):
        private = self.create(title='Private sentinel')
        public = self.create(title='Shared notes', visibility='public', variant='shared')
        folder = Folder.objects.create(owner=self.alice, name='Hidden path')
        Resource.objects.filter(pk=public.pk).update(folder=folder)
        comment = Comment.objects.create(resource=public, author=self.bob, body='Sensitive comment text not for audit')
        self.as_admin()
        self.assertEqual(self.client.get('/api/manage/resources/').data['count'], 1)
        for suffix in ['', 'download/', 'comments/']:
            self.assertEqual(self.client.get(f'/api/manage/resources/{private.pk}/{suffix}').status_code, 404)
        response = self.client.patch(f'/api/manage/resources/{public.pk}/', {'is_blocked': True}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('folder_id', response.data)
        self.assertNotIn('Hidden path', str(response.data))
        self.assertEqual(self.client.get('/api/resources/').data['count'], 0)
        downloaded = self.client.get(f'/api/manage/resources/{public.pk}/download/')
        self.assertEqual(downloaded.status_code, 200)
        self.assertTrue(b''.join(downloaded.streaming_content).startswith(b'%PDF-'))
        self.assertEqual(self.client.delete(f'/api/manage/comments/{comment.pk}/').status_code, 204)
        self.assertFalse(Comment.objects.filter(pk=comment.pk).exists())
        self.assertNotIn('Sensitive comment', str(list(LogEntry.objects.values())))
        Resource.objects.filter(pk=public.pk).update(visibility='private')
        for suffix in ['', 'comments/', 'download/']:
            self.assertEqual(self.client.get(f'/api/manage/resources/{public.pk}/{suffix}').status_code, 404)
        self.assertEqual(self.client.patch(f'/api/manage/resources/{public.pk}/', {'is_blocked': False}, format='json').status_code, 404)

    def test_management_needs_csrf_and_technical_admin_requires_superuser(self):
        guarded = APIClient(enforce_csrf_checks=True)
        guarded.force_login(self.admin_user)
        self.assertEqual(guarded.post('/api/manage/invitations/').status_code, 403)
        self.alice.is_staff = True
        self.alice.save(update_fields=['is_staff'])
        guarded.force_login(self.alice)
        self.assertEqual(guarded.get('/admin/').status_code, 302)


class ManagementConcurrencyTests(TransactionTestCase):
    setUp = test_concurrency.ConcurrencyTests.setUp
    run_concurrently = test_concurrency.ConcurrencyTests.run_concurrently
    def test_revoke_and_redeem_share_invitation_lock(self):
        invitation, token = issue_invitation(self.alice)

        def operation(index):
            client = APIClient()
            if index == 0:
                client.force_authenticate(self.admin_user if hasattr(self, 'admin_user') else self.alice)
                return client.post(f'/api/manage/invitations/{invitation.pk}/revoke/').status_code
            return client.post('/api/register/', {'username': 'racing_new_member', 'password': 'Reliable-long-password-156!', 'invitation': token}, format='json').status_code

        self.alice.is_staff = True
        self.alice.is_superuser = True
        self.alice.save(update_fields=['is_staff', 'is_superuser'])
        results = self.run_concurrently(operation)
        self.assertIn(results, [[200, 400], [409, 201]])
        invitation.refresh_from_db()
        self.assertFalse(invitation.used_at and invitation.revoked_at)
