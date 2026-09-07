from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TransactionTestCase
from rest_framework.test import APIClient

from library.models import Attachment, Folder, Resource
from library.services import storage_path
from .test_api import LibraryTestCase
from . import test_concurrency


class FolderTests(LibraryTestCase):
    def folder(self, name='Notes', parent=None):
        response = self.client.post('/api/folders/', {'name': name, 'parent_id': str(parent.pk) if parent else None}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return Folder.objects.get(pk=response.data['id'])

    def test_upload_without_courses_works_and_defaults_unfiled(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from library.demo_pdf import make_pdf
        self.course.delete()
        response = self.client.post('/api/resources/', {'title': 'No course needed', 'file': SimpleUploadedFile('note.pdf', make_pdf(['Original text']))}, format='multipart')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data['course_id'])
        self.assertIsNone(response.data['folder_id'])
        self.assertEqual(response.data['visibility'], 'private')

    def test_names_are_normalized_unique_per_parent_and_owner(self):
        root = self.folder('  Notes  ')
        self.assertEqual(root.name, 'Notes')
        self.assertEqual(self.client.post('/api/folders/', {'name': 'notes'}, format='json').status_code, 409)
        child = self.folder('Notes', root)
        self.assertEqual(child.parent_id, root.pk)
        self.client.force_authenticate(self.bob)
        self.folder('Notes')

    def test_database_checks_root_duplicates_and_self_parent(self):
        folder = self.folder()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Folder.objects.create(owner=self.alice, name='notes')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Folder.objects.filter(pk=folder.pk).update(parent=folder)

    def test_invalid_folder_names(self):
        for name in ['', ' ', '.', '..', 'a/b', 'a\\b', 'x\x00y', 'a' * 81]:
            self.assertEqual(self.client.post('/api/folders/', {'name': name}, format='json').status_code, 400)

    def test_folder_tree_depth_cycle_and_descendant_height(self):
        root = self.folder('Root')
        branch = self.folder('Branch', root)
        leaf = self.folder('Leaf', branch)
        fourth = self.folder('Fourth', leaf)
        fifth = self.folder('Fifth', fourth)
        self.assertEqual(self.client.post('/api/folders/', {'name': 'Too deep', 'parent_id': str(fifth.pk)}, format='json').status_code, 409)
        self.assertEqual(self.client.patch(f'/api/folders/{root.pk}/', {'parent_id': str(leaf.pk)}, format='json').status_code, 409)
        self.assertEqual(self.client.patch(f'/api/folders/{branch.pk}/', {'parent_id': str(branch.pk)}, format='json').status_code, 409)
        separate = self.folder('Separate')
        self.assertEqual(self.client.patch(f'/api/folders/{root.pk}/', {'parent_id': str(separate.pk)}, format='json').status_code, 409)
        self.assertEqual(self.client.patch(f'/api/folders/{leaf.pk}/', {'parent_id': str(separate.pk)}, format='json').status_code, 200)

    def test_folder_scoping_lazy_children_and_ancestors(self):
        root = self.folder()
        child = self.folder('Child', root)
        response = self.client.get('/api/folders/')
        self.assertEqual(response.data['count'], 1)
        self.assertTrue(response.data['results'][0]['has_children'])
        self.assertEqual(self.client.get('/api/folders/', {'parent_id': root.pk}).data['results'][0]['id'], str(child.pk))
        self.assertEqual([item['name'] for item in self.client.get(f'/api/folders/{child.pk}/').data['ancestors']], ['Notes', 'Child'])
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get('/api/folders/').data['count'], 0)
        for method, path, data in [('get', f'/api/folders/{root.pk}/', {}), ('patch', f'/api/folders/{root.pk}/', {'name': 'Other'}), ('delete', f'/api/folders/{root.pk}/', {}), ('post', '/api/folders/', {'name': 'Hidden child', 'parent_id': str(root.pk)})]:
            self.assertEqual(getattr(self.client, method)(path, data, format='json').status_code, 404)
        self.assertEqual(self.client.get('/api/folders/', {'parent_id': root.pk}).status_code, 404)

    def test_nonempty_folder_cannot_delete_and_empty_delete_works(self):
        root = self.folder()
        child = self.folder('Child', root)
        self.assertEqual(self.client.delete(f'/api/folders/{root.pk}/').status_code, 409)
        self.assertEqual(self.client.delete(f'/api/folders/{child.pk}/').status_code, 204)
        resource = self.create()
        self.client.patch(f'/api/resources/{resource.pk}/', {'folder_id': str(root.pk)}, format='json')
        self.assertEqual(self.client.delete(f'/api/folders/{root.pk}/').status_code, 409)
        self.client.patch(f'/api/resources/{resource.pk}/', {'folder_id': None}, format='json')
        self.assertEqual(self.client.delete(f'/api/folders/{root.pk}/').status_code, 204)

    def test_private_paths_never_appear_in_shared_results(self):
        folder = self.folder('Private-name-sentinel')
        resource = self.create(visibility='public')
        original_hash = resource.attachment.sha256
        response = self.client.patch(f'/api/resources/{resource.pk}/', {'folder_id': str(folder.pk)}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['folder_id'], str(folder.pk))
        resource.refresh_from_db()
        self.assertEqual(resource.visibility, 'public')
        self.assertEqual(resource.attachment.sha256, original_hash)
        self.client.force_authenticate(self.bob)
        for path in ['/api/resources/', f'/api/resources/{resource.pk}/']:
            response = self.client.get(path)
            self.assertNotIn('folder_id', str(response.data))
            self.assertNotIn('Private-name-sentinel', str(response.data))
        self.assertEqual(self.client.get('/api/resources/', {'scope': 'shared', 'folder_id': folder.pk}).status_code, 400)
        self.assertEqual(self.client.get('/api/resources/', {'scope': 'mine', 'folder_id': folder.pk}).status_code, 404)

    def test_folder_search_includes_descendants_but_browsing_is_direct(self):
        root = self.folder()
        child = self.folder('Child', root)
        resource = self.create(title='Unique sentinel')
        Resource.objects.filter(pk=resource.pk).update(folder=child)
        self.assertEqual(self.client.get('/api/resources/', {'scope': 'mine', 'folder_id': root.pk}).data['count'], 0)
        self.assertEqual(self.client.get('/api/resources/', {'scope': 'mine', 'folder_id': root.pk, 'q': 'sentinel'}).data['count'], 1)
        self.assertEqual(self.client.get('/api/resources/', {'scope': 'mine', 'folder_id': 'unfiled'}).data['count'], 0)

    def test_bulk_atomic_ownership_and_invalid_target(self):
        folder = self.folder()
        resource = self.create(visibility='public')
        other_folder = Folder.objects.create(owner=self.bob, name='Private')
        other_resource = Resource.objects.create(owner=self.bob, title='Other')
        for values, expected in [
            ({'action': 'move', 'ids': [str(resource.pk)], 'folder_id': str(other_folder.pk)}, 404),
            ({'action': 'move', 'ids': [str(resource.pk), str(other_resource.pk)], 'folder_id': str(folder.pk)}, 404),
            ({'action': 'delete', 'ids': [str(resource.pk), str(other_resource.pk)]}, 404),
            ({'action': 'move', 'ids': [str(resource.pk)]}, 400),
            ({'action': 'delete', 'ids': [str(resource.pk), str(resource.pk)]}, 400),
        ]:
            self.assertEqual(self.client.post('/api/resources/bulk/', values, format='json').status_code, expected)
            resource.refresh_from_db()
            self.assertIsNone(resource.folder_id)
        with self.captureOnCommitCallbacks(execute=True):
            result = self.client.post('/api/resources/bulk/', {'action': 'delete', 'ids': [str(resource.pk)]}, format='json')
        self.assertEqual(result.data['processed'], 1)
        self.assertFalse(Resource.objects.filter(pk=resource.pk).exists())

    def test_hundred_file_move_pagination_and_hash_preservation(self):
        template = self.create(visibility='public')
        folder = self.folder()
        rows = [self.create(title=f'Batch {index}', visibility='public', variant=str(index)) for index in range(100)]
        ids = [str(item.pk) for item in rows]
        result = self.client.post('/api/resources/bulk/', {'action': 'move', 'ids': ids, 'folder_id': str(folder.pk)}, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(Resource.objects.filter(folder=folder, visibility='public').count(), 100)
        self.assertTrue(storage_path(template.attachment.storage_key).exists())
        self.assertEqual(self.client.post('/api/resources/bulk/', {'action': 'move', 'ids': [*ids, str(template.pk)], 'folder_id': None}, format='json').status_code, 400)
        for size in [25, 50, 100]:
            self.assertEqual(self.client.get('/api/folders/', {'page_size': size}).status_code, 200)
            response = self.client.get('/api/resources/', {'scope': 'mine', 'folder_id': str(folder.pk), 'page_size': size})
            self.assertEqual(len(response.data['results']), size)
            self.assertEqual(response.data['count'], 100)
        self.assertEqual(self.client.get('/api/folders/', {'page_size': 101}).status_code, 400)


class FolderIdentifierTests(LibraryTestCase):
    def test_malformed_folder_identifiers_return_not_found(self):
        self.assertEqual(self.client.get('/api/folders/not-a-uuid/').status_code, 404)
        self.assertEqual(self.client.patch('/api/folders/not-a-uuid/', {'name': 'Renamed'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete('/api/folders/not-a-uuid/').status_code, 404)


class FolderConcurrencyTests(TransactionTestCase):
    setUp = test_concurrency.ConcurrencyTests.setUp
    run_concurrently = test_concurrency.ConcurrencyTests.run_concurrently
    def test_opposite_folder_moves_cannot_create_cycle(self):
        first = Folder.objects.create(owner=self.alice, name='First')
        second = Folder.objects.create(owner=self.alice, name='Second')

        def operation(index):
            client = APIClient()
            client.force_authenticate(get_user_model().objects.get(pk=self.alice.pk))
            source, target = (first, second) if index == 0 else (second, first)
            return client.patch(f'/api/folders/{source.pk}/', {'parent_id': str(target.pk)}, format='json').status_code

        self.assertEqual(sorted(self.run_concurrently(operation)), [200, 409])

    def test_move_and_delete_folder_serialize(self):
        folder = Folder.objects.create(owner=self.alice, name='Destination')

        def operation(index):
            client = APIClient()
            client.force_authenticate(get_user_model().objects.get(pk=self.alice.pk))
            if index == 0:
                return client.delete(f'/api/folders/{folder.pk}/').status_code
            return client.post('/api/resources/bulk/', {'action': 'move', 'ids': [str(self.resource.pk)], 'folder_id': str(folder.pk)}, format='json').status_code

        self.assertIn(self.run_concurrently(operation), [[204, 404], [409, 200]])
