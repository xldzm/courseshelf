import uuid

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Exists, F, OuterRef, Q
from django.db.models.functions import Lower, Trim, Upper


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    display_name = models.CharField(max_length=60, blank=True, default='')
    bio = models.CharField(max_length=500, blank=True, default='')
    avatar_color = models.CharField(max_length=10, choices=[('sage', 'Sage'), ('blue', 'Blue'), ('violet', 'Violet'), ('amber', 'Amber')], default='sage')
    avatar_key = models.CharField(max_length=255, blank=True, default='')
    avatar_media_type = models.CharField(max_length=100, blank=True, default='')
    avatar_size = models.PositiveIntegerField(default=0)
    avatar_sha256 = models.CharField(max_length=64, blank=True, default='')

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(avatar_color__in=['sage', 'blue', 'violet', 'amber']), name='profile_avatar_color_valid')]


class Invitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    token_hash = models.CharField(max_length=64, unique=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='issued_invitations')
    used_by = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='invitation')
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(expires_at__gt=F('created_at')), name='invite_positive_duration'),
            models.CheckConstraint(condition=(Q(used_by__isnull=True, used_at__isnull=True) | Q(used_by__isnull=False, used_at__isnull=False)), name='invite_redemption_consistent'),
        ]


class Course(models.Model):
    code = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['code']
        constraints = [models.CheckConstraint(condition=Q(code=Upper(Trim(F('code')))) & ~Q(code=''), name='course_code_canonical')]

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def clean(self):
        self.code = self.code.strip().upper()
        super().clean()

    def __str__(self):
        return f'{self.code} 路 {self.name}'


class Folder(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='folders')
    parent = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='children')
    name = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'id']
        constraints = [
            models.UniqueConstraint(Lower('name'), 'owner', 'parent', name='folder_sibling_name_unique', nulls_distinct=False),
            models.CheckConstraint(condition=Q(name=Trim(F('name'))) & ~Q(name=''), name='folder_name_not_blank'),
            models.CheckConstraint(condition=Q(parent__isnull=True) | ~Q(parent=F('id')), name='folder_not_own_parent'),
        ]
        indexes = [models.Index(fields=['owner', 'parent', 'name'], name='folder_owner_parent')]


class ResourceQuerySet(models.QuerySet):
    def visible_to(self, user):
        if not user.is_authenticated or not user.is_active:
            return self.none()
        return self.filter(
            Q(owner=user) |
            Q(visibility='public', is_blocked=False) |
            (Q(visibility='restricted', is_blocked=False) & Exists(ResourceMember.objects.filter(resource=OuterRef('pk'), user=user)))
        )


class Resource(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='resources')
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name='resources', null=True, blank=True)
    folder = models.ForeignKey(Folder, on_delete=models.PROTECT, related_name='resources', null=True, blank=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='', max_length=2000)
    visibility = models.CharField(max_length=10, choices=[('private', 'Private'), ('public', 'Public'), ('restricted', 'Restricted')], default='private')
    is_blocked = models.BooleanField(default=False)
    tags = models.ManyToManyField('Tag', through='ResourceTag', related_name='resources')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    objects = ResourceQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(visibility__in=['private', 'public', 'restricted']), name='resource_visibility_valid'),
            models.CheckConstraint(condition=Q(title__regex=r'\S'), name='resource_title_not_blank'),
        ]
        indexes = [
            models.Index(fields=['owner', '-created_at', 'id'], name='resource_owner_time'),
            models.Index(fields=['owner', 'folder', '-updated_at', 'id'], name='resource_owner_folder_time'),
            models.Index(fields=['course', '-created_at', 'id'], condition=Q(visibility='public', is_blocked=False), name='resource_shared_course'),
        ]

    def __str__(self):
        return self.title


class Attachment(models.Model):
    FILE_KINDS = [('pdf', 'PDF'), ('markdown', 'Markdown'), ('text', 'Plain text')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource = models.OneToOneField(Resource, on_delete=models.CASCADE, related_name='attachment')
    storage_key = models.CharField(max_length=255, unique=True)
    original_name = models.CharField(max_length=255)
    file_kind = models.CharField(max_length=16, choices=FILE_KINDS, default='pdf')
    file_extension = models.CharField(max_length=16, default='.pdf')
    syntax_language = models.CharField(max_length=32, default='pdf')
    media_type = models.CharField(max_length=100, default='application/pdf')
    size_bytes = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(size_bytes__gte=0, size_bytes__lte=31457280), name='attachment_size_valid')]


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)

    class Meta:
        ordering = ['name']
        constraints = [models.CheckConstraint(condition=Q(name=Lower(Trim(F('name')))) & ~Q(name=''), name='tag_name_canonical')]

    def __str__(self):
        return self.name


class ResourceTag(models.Model):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE)
    tag = models.ForeignKey(Tag, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['resource', 'tag'], name='resource_tag_unique')]


class ResourceMember(models.Model):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name='members')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='shared_resources')
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='granted_resource_memberships')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['resource', 'user'], name='resource_member_unique')]
        indexes = [models.Index(fields=['user', 'resource'], name='member_user_resource')]


class SearchIndex(models.Model):
    resource = models.OneToOneField(Resource, primary_key=True, on_delete=models.CASCADE, related_name='search_index')
    extracted_text = models.TextField(default='', blank=True)
    body_en_vector = SearchVectorField(null=True)
    body_zh_vector = SearchVectorField(null=True)
    search_en_vector = SearchVectorField(null=True)
    search_zh_vector = SearchVectorField(null=True)
    indexed_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [GinIndex(fields=['search_en_vector'], name='search_en_gin'), GinIndex(fields=['search_zh_vector'], name='search_zh_gin')]


class ExtractionJob(models.Model):
    STATES = [(state, state) for state in ['queued', 'processing', 'retry_wait', 'ready', 'unavailable', 'failed']]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resource = models.OneToOneField(Resource, on_delete=models.CASCADE, related_name='extraction_job')
    status = models.CharField(max_length=20, choices=STATES, default='queued')
    attempts = models.PositiveSmallIntegerField(default=0)
    available_at = models.DateTimeField()
    lease_token = models.UUIDField(null=True, blank=True)
    lease_expires_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=64, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(status__in=['queued', 'processing', 'retry_wait', 'ready', 'unavailable', 'failed']), name='job_status_valid'),
            models.CheckConstraint(condition=Q(attempts__gte=0, attempts__lte=3), name='job_attempts_valid'),
            models.CheckConstraint(condition=(Q(status='processing', lease_token__isnull=False, lease_expires_at__isnull=False) | (~Q(status='processing') & Q(lease_token__isnull=True, lease_expires_at__isnull=True))), name='job_lease_consistent'),
        ]
        indexes = [models.Index(fields=['status', 'available_at'], name='job_available'), models.Index(fields=['lease_expires_at'], condition=Q(status='processing'), name='job_expired_lease')]


class Bookmark(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    resource = models.ForeignKey(Resource, on_delete=models.SET_NULL, null=True, related_name='bookmarks')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'resource'], name='bookmark_unique')]


class Rating(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name='ratings')
    score = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'resource'], name='rating_unique'), models.CheckConstraint(condition=Q(score__gte=1, score__lte=5), name='rating_range')]


class Comment(models.Model):
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name='comments')
    body = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [models.CheckConstraint(condition=Q(body__regex=r'\S'), name='comment_not_blank')]
