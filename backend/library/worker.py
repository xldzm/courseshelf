import json
import subprocess
import sys
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .indexing import language_parts, refresh_index
from .models import ExtractionJob, Resource
from .services import storage_path


def claim_job():
    now = timezone.now()
    eligible = Q(status__in=['queued', 'retry_wait'], available_at__lte=now) | Q(status='processing', lease_expires_at__lte=now)
    with transaction.atomic():
        queryset = ExtractionJob.objects.select_for_update(skip_locked=True).filter(eligible).order_by('available_at', 'id')
        for job in queryset[:20]:
            if job.attempts >= 3:
                job.status = 'failed'
                job.error_code = 'retry_exhausted'
                job.lease_token = None
                job.lease_expires_at = None
                job.save()
                continue
            job.status = 'processing'
            job.attempts += 1
            job.lease_token = uuid.uuid4()
            job.lease_expires_at = now + timedelta(seconds=settings.PDF_TIMEOUT_SECONDS + 120)
            job.error_code = ''
            job.save()
            return job
    return None


def parse_job(job):
    try:
        resource = Resource.objects.select_related('attachment').get(pk=job.resource_id)
    except Resource.DoesNotExist:
        return {'error': 'deleted'}
    if resource.attachment.file_kind in {'markdown', 'text'}:
        try:
            text = storage_path(resource.attachment.storage_key).read_text(encoding='utf-8').replace('\x00', '').strip()
        except FileNotFoundError:
            return {'error': 'file_missing'}
        except UnicodeDecodeError:
            return {'error': 'invalid_text'}
        if len(text) > settings.PDF_MAX_TEXT_CHARS:
            return {'error': 'text_limit'}
        return {'text': text} if text else {'error': 'no_text'}
    limits = {'seconds': settings.PDF_TIMEOUT_SECONDS, 'memory_mb': settings.PDF_MEMORY_MB, 'pages': settings.PDF_MAX_PAGES, 'characters': settings.PDF_MAX_TEXT_CHARS}
    try:
        result = subprocess.run(
            [sys.executable, str(Path(__file__).with_name('pdf_extract.py')), str(storage_path(resource.attachment.storage_key)), json.dumps(limits)],
            capture_output=True, timeout=settings.PDF_TIMEOUT_SECONDS, check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0,
        )
        if result.returncode != 0:
            return {'error': 'resource_limit'}
        return json.loads(result.stdout.decode('utf-8'))
    except subprocess.TimeoutExpired:
        return {'error': 'timeout'}
    except (ValueError, OSError):
        return {'error': 'system_error'}


def finish_job(claim, result):
    body_parts = language_parts(result['text']) if not result.get('error') else None
    with transaction.atomic():
        resource = Resource.objects.select_for_update().filter(pk=claim.resource_id).first()
        if resource is None:
            return False
        job = ExtractionJob.objects.select_for_update().get(pk=claim.pk)
        if job.status != 'processing' or job.lease_token != claim.lease_token:
            return False
        error = result.get('error', '')
        if not error:
            refresh_index(resource, body=result['text'], body_parts=body_parts)
            job.status = 'ready'
        elif error in ['no_text', 'encrypted', 'page_limit', 'text_limit']:
            job.status = 'unavailable'
        elif error in ['system_error', 'file_missing'] and job.attempts < 3:
            job.status = 'retry_wait'
            job.available_at = timezone.now() + timedelta(seconds=30 * job.attempts)
        else:
            job.status = 'failed'
        job.error_code = error
        job.lease_token = None
        job.lease_expires_at = None
        job.save()
        return True


def process_one():
    job = claim_job()
    if job is None:
        return False
    try:
        finish_job(job, parse_job(job))
    except Exception:
        finish_job(job, {'error': 'system_error'})
    return True
