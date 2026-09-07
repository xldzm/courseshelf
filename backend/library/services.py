import hashlib
import logging
import os
import re
import secrets
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from .indexing import refresh_index
from .file_types import classify_filename
from .models import Attachment, Course, ExtractionJob, Invitation, Resource, ResourceTag, SearchIndex, Tag
from .organization import lock_owner, owned_folder


logger = logging.getLogger(__name__)


class DuplicateUpload(APIException):
    status_code = 409
    default_code = 'duplicate_upload'

    def __init__(self, title):
        super().__init__(f'You already uploaded this file as "{title}".')


def reject_duplicate(owner, sha256):
    existing = Attachment.objects.filter(resource__owner=owner, sha256=sha256).select_related('resource').first()
    if existing:
        raise DuplicateUpload(existing.resource.title)


def issue_invitation(creator, days=7):
    token = secrets.token_urlsafe(32)
    invitation = Invitation.objects.create(
        created_by=creator, token_hash=hashlib.sha256(token.encode()).hexdigest(),
        expires_at=timezone.now() + timedelta(days=days),
    )
    return invitation, token


def storage_path(key):
    root = settings.MEDIA_ROOT.resolve()
    target = (root / key).resolve()
    if target == root or root not in target.parents:
        raise ValueError('Invalid storage key.')
    return target


def remove_file(key):
    try:
        storage_path(key).unlink(missing_ok=True)
    except OSError:
        logger.warning('File cleanup deferred to storage reconciliation.')


def _clean_filename(upload):
    return _clean_filename_value(upload.name)


def _clean_filename_value(name):
    original_name = re.sub(r'[\x00-\x1f\x7f]', '', str(name).replace('\\', '/').split('/')[-1])[-255:]
    return original_name or 'untitled'


def classify_upload(upload):
    original_name = _clean_filename(upload)
    try:
        file_kind, expected_media, syntax_language, suffix = classify_filename(original_name)
    except ValueError as error:
        raise ValidationError({'file': 'This file extension is not supported.'}) from error
    if file_kind == 'pdf':
        declared = (getattr(upload, 'content_type', '') or '').lower()
        # Some legacy clients (and Django's SimpleUploadedFile) label uploads
        # as text/plain; the PDF signature remains the authoritative check.
        if declared not in {'', 'application/octet-stream', 'application/pdf', 'text/plain'}:
            raise ValidationError({'file': 'The MIME type does not match the PDF extension.'})
        signature = upload.read(5)
        upload.seek(0)
        if signature != b'%PDF-':
            raise ValidationError({'file': 'The file does not have a valid PDF signature.'})
        return 'pdf', 'application/pdf', 'pdf', suffix
    if file_kind == 'text' or file_kind == 'markdown':
        declared = (getattr(upload, 'content_type', '') or '').lower()
        accepted = {'', 'application/octet-stream', expected_media, 'text/plain', 'text/markdown'}
        if declared not in accepted:
            raise ValidationError({'file': 'The MIME type does not match the text extension.'})
        payload = upload.read()
        upload.seek(0)
        if payload.startswith(b'%PDF-') or b'\x00' in payload:
            raise ValidationError({'file': 'Text files must be UTF-8 text.'})
        try:
            payload.decode('utf-8')
        except UnicodeDecodeError as error:
            raise ValidationError({'file': 'Text files must be UTF-8 text.'}) from error
        return file_kind, expected_media, syntax_language, suffix


def save_upload(upload):
    original_name = _clean_filename(upload)
    file_kind, media_type, syntax_language, suffix = classify_upload(upload)
    max_bytes = min(settings.MAX_FILE_BYTES, getattr(settings, 'MAX_PDF_BYTES', settings.MAX_FILE_BYTES))
    if not 0 < upload.size <= max_bytes:
        raise ValidationError({'file': 'Files must be non-empty and at most 30 MB.'})
    key = f'files/{uuid.uuid4().hex}{Path(original_name).suffix.lower()}'
    target = storage_path(key)
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    total = 0
    try:
        with target.open('xb') as destination:
            for chunk in upload.chunks():
                total += len(chunk)
                if total > max_bytes:
                    raise ValidationError({'file': 'File exceeds the 30 MB limit.'})
                destination.write(chunk)
                digest.update(chunk)
    except Exception:
        remove_file(key)
        raise
    return {'storage_key': key, 'original_name': original_name, 'file_kind': file_kind, 'media_type': media_type, 'file_extension': suffix, 'syntax_language': syntax_language, 'size_bytes': total, 'sha256': digest.hexdigest()}


def save_pdf(upload):
    if not _clean_filename(upload).lower().endswith('.pdf'):
        raise ValidationError({'file': 'Only PDF files are supported.'})
    return save_upload(upload)


def set_tags(resource, names):
    tags = [Tag.objects.get_or_create(name=name)[0] for name in sorted(set(names))]
    ResourceTag.objects.filter(resource=resource).delete()
    ResourceTag.objects.bulk_create([ResourceTag(resource=resource, tag=tag) for tag in tags])


def create_resource(owner, values, upload):
    attachment_values = save_upload(upload)
    try:
        with transaction.atomic():
            lock_owner(owner)
            reject_duplicate(owner, attachment_values['sha256'])
            title = values.get('title', '').strip() or Path(attachment_values['original_name']).stem
            values['title'] = title[:200] or 'Untitled'
            course_id = values.pop('course_id', None)
            course = get_object_or_404(Course, pk=course_id, is_active=True) if course_id else None
            folder = owned_folder(owner, values.pop('folder_id', None))
            tags = values.pop('tags', [])
            resource = Resource.objects.create(owner=owner, course=course, folder=folder, **values)
            Attachment.objects.create(resource=resource, **attachment_values)
            SearchIndex.objects.create(resource=resource)
            ExtractionJob.objects.create(resource=resource, available_at=timezone.now())
            set_tags(resource, tags)
            refresh_index(resource)
            return resource
    except Exception:
        remove_file(attachment_values['storage_key'])
        raise


def create_text_resource(owner, values, filename, content):
    original_name = _clean_filename_value(filename)
    try:
        file_kind, media_type, syntax_language, suffix = classify_filename(original_name)
    except ValueError as error:
        raise ValidationError({'filename': 'This file extension is not supported.'}) from error
    if file_kind == 'pdf':
        raise ValidationError({'filename': 'Text resources require a text file extension.'})
    if not isinstance(content, str) or '\x00' in content:
        raise ValidationError({'content': 'Text content must be valid UTF-8 without NUL characters.'})
    payload = content.encode('utf-8')
    if len(payload) > settings.MAX_FILE_BYTES:
        raise ValidationError({'content': 'Text content exceeds the 30 MB limit.'})
    digest = hashlib.sha256(payload).hexdigest()
    key = f'files/{uuid.uuid4().hex}{suffix}'
    target = storage_path(key)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.write_bytes(payload)
        attachment_values = {
            'storage_key': key, 'original_name': original_name, 'file_kind': file_kind,
            'media_type': media_type, 'file_extension': suffix, 'syntax_language': syntax_language,
            'size_bytes': len(payload), 'sha256': digest,
        }
        with transaction.atomic():
            lock_owner(owner)
            # Empty drafts share a digest; only deduplicate actual content.
            if payload:
                reject_duplicate(owner, digest)
            title = values.get('title', '').strip() or Path(original_name).stem
            values['title'] = title[:200] or 'Untitled'
            course_id = values.pop('course_id', None)
            course = get_object_or_404(Course, pk=course_id, is_active=True) if course_id else None
            folder = owned_folder(owner, values.pop('folder_id', None))
            tags = values.pop('tags', [])
            resource = Resource.objects.create(owner=owner, course=course, folder=folder, **values)
            Attachment.objects.create(resource=resource, **attachment_values)
            SearchIndex.objects.create(resource=resource)
            ExtractionJob.objects.create(resource=resource, available_at=timezone.now())
            set_tags(resource, tags)
            refresh_index(resource, body=content, body_parts=(content, content))
            return resource
    except Exception:
        remove_file(key)
        raise


def locked_resource(user, resource_id):
    return get_object_or_404(Resource.objects.select_for_update(of=('self',)).visible_to(user), pk=resource_id)


def update_resource(resource, values):
    if 'course_id' in values:
        course_id = values.pop('course_id')
        if course_id != resource.course_id:
            resource.course = get_object_or_404(Course, pk=course_id, is_active=True) if course_id else None
    if 'folder_id' in values:
        resource.folder = owned_folder(resource.owner, values.pop('folder_id'))
    if 'tags' in values:
        set_tags(resource, values.pop('tags'))
    for key, value in values.items():
        setattr(resource, key, value)
    resource.save()
    refresh_index(resource)


def save_text_content(resource, content):
    if not isinstance(content, str):
        raise ValidationError({'content': 'Text content must be a string.'})
    if '\x00' in content:
        raise ValidationError({'content': 'Text content cannot contain NUL characters.'})
    payload = content.encode('utf-8')
    if len(payload) > settings.MAX_FILE_BYTES:
        raise ValidationError({'content': 'Text content exceeds the 30 MB limit.'})
    attachment = resource.attachment
    target = storage_path(attachment.storage_key)
    if attachment.file_kind not in {'markdown', 'text'}:
        raise ValidationError({'content': 'Only Markdown and plain text files can be edited.'})
    temporary = target.with_name(f'.{target.name}.{uuid.uuid4().hex}.tmp')
    backup = target.with_name(f'.{target.name}.{uuid.uuid4().hex}.bak')
    digest = hashlib.sha256(payload).hexdigest()
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        temporary.write_bytes(payload)
        if target.exists():
            os.replace(target, backup)
        os.replace(temporary, target)
        with transaction.atomic():
            locked = Attachment.objects.select_for_update().get(pk=attachment.pk)
            locked.size_bytes = len(payload)
            locked.sha256 = digest
            locked.save(update_fields=['size_bytes', 'sha256'])
            resource.updated_at = timezone.now()
            resource.save(update_fields=['updated_at'])
            job = resource.extraction_job
            job.status = 'queued'
            job.attempts = 0
            job.available_at = timezone.now()
            job.lease_token = None
            job.lease_expires_at = None
            job.error_code = ''
            job.save(update_fields=['status', 'attempts', 'available_at', 'lease_token', 'lease_expires_at', 'error_code', 'updated_at'])
            # Remove stale body terms immediately; the worker will populate the new text.
            refresh_index(resource, body='', body_parts=('', ''))
    except Exception:
        temporary.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        if backup.exists():
            os.replace(backup, target)
        raise
    else:
        transaction.on_commit(lambda: backup.unlink(missing_ok=True))


def delete_resource(resource):
    key = resource.attachment.storage_key
    resource.delete()
    transaction.on_commit(lambda: remove_file(key))
