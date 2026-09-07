import hashlib
import io
import json
import uuid

from django.contrib.admin.models import ADDITION
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Exists, F, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce, Substr
from django.http import FileResponse, Http404
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from PIL import Image, UnidentifiedImageError
from PIL.Image import DecompressionBombError
from rest_framework import permissions, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .indexing import apply_search
from .audit import audit
from .capabilities import capabilities
from .file_types import public_file_types
from .models import Bookmark, Comment, Course, Invitation, Profile, Rating, Resource, ResourceMember, Tag
from .serializers import CommentOutput, CourseOutput, ResourceInput, ResourceOutput
from .services import create_resource, create_text_resource, delete_resource, issue_invitation, locked_resource, save_text_content, storage_path, update_resource
from .organization import lock_owner, owned_folder, subtree
from .pagination import LibraryPagination


def user_info(user):
    profile = getattr(user, 'profile', None)
    return {
        'id': user.pk, 'username': user.username, 'is_staff': user.is_staff,
        'display_name': profile.display_name if profile else '',
        'bio': profile.bio if profile else '',
        'avatar_color': profile.avatar_color if profile else 'sage',
        'avatar_url': f'/api/profile/avatar/?user_id={user.pk}' if profile and profile.avatar_key else None,
        'date_joined': user.date_joined,
        'capabilities': capabilities(user),
    }


class ProfileView(APIView):
    def get(self, request):
        return Response(user_info(request.user))

    def patch(self, request):
        class ProfileInput(serializers.ModelSerializer):
            class Meta:
                model = Profile
                fields = ['display_name', 'bio', 'avatar_color']

        if set(request.data) - {'display_name', 'bio', 'avatar_color'}:
            raise ValidationError('Only display name, bio and avatar color can be edited here.')
        incoming = ProfileInput(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            profile, unused_created = Profile.objects.get_or_create(user=user)
            for field, value in incoming.validated_data.items():
                setattr(profile, field, value)
            profile.save()
            return Response(user_info(user))


class ProfileAvatarView(APIView):
    def _profile(self, request, allow_other=False, create=True):
        raw_id = request.query_params.get('user_id') if allow_other else None
        user = request.user if not raw_id else get_object_or_404(get_user_model(), pk=raw_id, is_active=True)
        if create:
            profile, unused_created = Profile.objects.get_or_create(user=user)
        else:
            profile = Profile.objects.filter(user=user).first()
        return user, profile

    def get(self, request):
        user, profile = self._profile(request, allow_other=True, create=False)
        if not profile or not profile.avatar_key:
            raise Http404('Avatar not found.')
        try:
            handle = storage_path(profile.avatar_key).open('rb')
        except FileNotFoundError as error:
            raise Http404('Avatar is temporarily unavailable.') from error
        response = FileResponse(handle, content_type=profile.avatar_media_type or 'image/webp')
        response['Cache-Control'] = 'private, no-store'
        return response

    def put(self, request):
        upload = request.FILES.get('file')
        if upload is None:
            raise ValidationError({'file': 'Choose a PNG, JPEG, or WebP image.'})
        if not 0 < upload.size <= 2 * 1024 * 1024:
            raise ValidationError({'file': 'Avatar images must be non-empty and at most 2 MB.'})
        payload = upload.read()
        try:
            image = Image.open(io.BytesIO(payload))
            image.verify()
            image = Image.open(io.BytesIO(payload))
            if image.format not in {'PNG', 'JPEG', 'WEBP'}:
                raise ValidationError({'file': 'Only PNG, JPEG, and WebP images are supported.'})
            if image.width > 4096 or image.height > 4096:
                raise ValidationError({'file': 'Avatar dimensions must be 4096 pixels or smaller.'})
            image.thumbnail((256, 256), Image.Resampling.LANCZOS)
            if image.mode not in {'RGB', 'RGBA'}:
                image = image.convert('RGBA' if 'A' in image.getbands() else 'RGB')
            output = io.BytesIO()
            image.save(output, format='WEBP', quality=85, method=6)
            encoded = output.getvalue()
        except (UnidentifiedImageError, DecompressionBombError, OSError) as error:
            raise ValidationError({'file': 'The uploaded file is not a valid image.'}) from error
        user, profile = self._profile(request)
        key = f'avatars/{uuid.uuid4().hex}.webp'
        target = storage_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        old_key = profile.avatar_key
        try:
            target.write_bytes(encoded)
            with transaction.atomic():
                locked = Profile.objects.select_for_update().get(pk=profile.pk)
                locked.avatar_key = key
                locked.avatar_media_type = 'image/webp'
                locked.avatar_size = len(encoded)
                locked.avatar_sha256 = hashlib.sha256(encoded).hexdigest()
                locked.save(update_fields=['avatar_key', 'avatar_media_type', 'avatar_size', 'avatar_sha256'])
        except Exception:
            target.unlink(missing_ok=True)
            raise
        if old_key:
            transaction.on_commit(lambda: storage_path(old_key).unlink(missing_ok=True))
        user.refresh_from_db()
        return Response(user_info(user))

    def delete(self, request):
        user, profile = self._profile(request)
        old_key = profile.avatar_key
        if old_key:
            profile.avatar_key = ''
            profile.avatar_media_type = ''
            profile.avatar_size = 0
            profile.avatar_sha256 = ''
            profile.save(update_fields=['avatar_key', 'avatar_media_type', 'avatar_size', 'avatar_sha256'])
            transaction.on_commit(lambda: storage_path(old_key).unlink(missing_ok=True))
        user.refresh_from_db()
        return Response(user_info(user))


class UserSearchView(APIView):
    def get(self, request):
        query = request.query_params.get('q', '').strip()
        if len(query) < 2:
            return Response([])
        User = get_user_model()
        rows = User.objects.filter(is_active=True).exclude(pk=request.user.pk).filter(
            Q(username__icontains=query) | Q(profile__display_name__icontains=query)
        ).select_related('profile').order_by('username')[:20]
        return Response([{
            'id': user.pk,
            'username': user.username,
            'display_name': getattr(user.profile, 'display_name', '') if hasattr(user, 'profile') else '',
            'avatar_url': f'/api/profile/avatar/?user_id={user.pk}' if getattr(user, 'profile', None) and user.profile.avatar_key else None,
        } for user in rows])


class FileTypesView(APIView):
    def get(self, request):
        return Response(public_file_types())


class PasswordChangeView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        class PasswordInput(serializers.Serializer):
            current_password = serializers.CharField(max_length=256, trim_whitespace=False)
            new_password = serializers.CharField(max_length=256, trim_whitespace=False)

        incoming = PasswordInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        with transaction.atomic():
            user = get_user_model().objects.select_for_update().get(pk=request.user.pk)
            if not user.check_password(values['current_password']):
                raise ValidationError({'current_password': 'Your current password is incorrect.'})
            if values['current_password'] == values['new_password']:
                raise ValidationError({'new_password': 'Choose a different password.'})
            try:
                validate_password(values['new_password'], user)
            except DjangoValidationError as error:
                raise ValidationError({'new_password': error.messages}) from error
            user.set_password(values['new_password'])
            user.save(update_fields=['password'])
        update_session_auth_hash(request, user)
        return Response({'user': user_info(user), 'csrf_token': get_token(request)})


class SessionView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        return Response({'csrf_token': get_token(request), 'user': user_info(request.user) if request.user.is_authenticated else None})


@method_decorator(csrf_protect, name='dispatch')
class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        username = request.data.get('username', '')
        password = request.data.get('password', '')
        if not isinstance(username, str) or not isinstance(password, str) or len(username) > 150 or len(password) > 256:
            raise ValidationError('Invalid credentials.')
        user = authenticate(request, username=username, password=password)
        if user is None:
            raise ValidationError('Invalid credentials.')
        login(request, user)
        return Response({'user': user_info(user), 'csrf_token': get_token(request)})


@method_decorator(csrf_protect, name='dispatch')
class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'

    def post(self, request):
        class RegistrationInput(serializers.Serializer):
            username = serializers.RegexField(r'^[a-zA-Z0-9_]{3,30}$')
            display_name = serializers.CharField(max_length=60, allow_blank=True, required=False, default='')
            password = serializers.CharField(max_length=256, trim_whitespace=False)
            invitation = serializers.CharField(max_length=100)

        incoming = RegistrationInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        User = get_user_model()
        candidate = User(username=values['username'])
        try:
            validate_password(values['password'], candidate)
        except DjangoValidationError as error:
            raise ValidationError({'password': error.messages}) from error
        candidate.set_password(values['password'])
        try:
            with transaction.atomic():
                invitation = Invitation.objects.select_for_update().filter(token_hash=hashlib.sha256(values['invitation'].encode()).hexdigest()).first()
                if not invitation or invitation.used_at or invitation.revoked_at or invitation.expires_at <= timezone.now():
                    raise ValidationError({'invitation': 'Invitation is invalid or no longer available.'})
                candidate.save()
                Profile.objects.create(user=candidate, display_name=values['display_name'])
                invitation.used_by = candidate
                invitation.used_at = timezone.now()
                invitation.save(update_fields=['used_by', 'used_at'])
        except IntegrityError as error:
            raise ValidationError({'username': 'Unable to register this username.'}) from error
        login(request, candidate, backend='django.contrib.auth.backends.ModelBackend')
        return Response({'user': user_info(candidate), 'csrf_token': get_token(request)}, status=201)


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=204)


class InviteView(APIView):
    def post(self, request):
        if not capabilities(request.user)['manage_invitations']:
            raise PermissionDenied()
        with transaction.atomic():
            invitation, token = issue_invitation(request.user)
            audit(request.user, invitation, 'issue_invitation', ADDITION)
        return Response({'invitation': token, 'expires_at': invitation.expires_at}, status=201)


def resource_queryset(user, base=None):
    ratings = Rating.objects.filter(resource=OuterRef('pk')).values('resource')
    queryset = Resource.objects.visible_to(user) if base is None else base
    return queryset.select_related('owner__profile', 'course', 'attachment', 'extraction_job').prefetch_related('tags').annotate(
        average_rating=Subquery(ratings.annotate(value=Avg('score')).values('value')),
        rating_count=Coalesce(Subquery(ratings.annotate(value=Count('id')).values('value')), Value(0)),
        is_bookmarked=Exists(Bookmark.objects.filter(user=user, resource=OuterRef('pk'))),
        my_rating=Subquery(Rating.objects.filter(user=user, resource=OuterRef('pk')).values('score')[:1]),
        excerpt=Substr('search_index__extracted_text', 1, 300),
    )


class CourseViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Course.objects.all()
    serializer_class = CourseOutput
    pagination_class = None


class TagView(APIView):
    def get(self, request):
        tags = Tag.objects.filter(resources__in=Resource.objects.visible_to(request.user)).distinct().order_by('name')[:100]
        return Response(list(tags.values_list('name', flat=True)))


class ResourceViewSet(viewsets.GenericViewSet):
    serializer_class = ResourceOutput
    pagination_class = LibraryPagination

    def get_queryset(self):
        return resource_queryset(self.request.user)

    def list(self, request):
        queryset = self.get_queryset()
        scope = request.query_params.get('scope', 'shared')
        if scope == 'mine':
            queryset = queryset.filter(owner=request.user)
        elif scope == 'shared':
            queryset = queryset.filter(visibility__in=['public', 'restricted'], is_blocked=False)
        else:
            raise ValidationError({'scope': 'Use shared or mine.'})
        folder_filter = request.query_params.get('folder_id')
        if folder_filter:
            if scope != 'mine':
                raise ValidationError({'folder_id': 'Folders are private to My files.'})
            if folder_filter == 'unfiled':
                queryset = queryset.filter(folder__isnull=True)
            else:
                folder_id = serializers.UUIDField().run_validation(folder_filter)
                owned_folder(request.user, folder_id)
                identifiers = subtree(request.user, folder_id)[0] if request.query_params.get('q', '').strip() else {folder_id}
                queryset = queryset.filter(folder_id__in=identifiers)
        course_id = request.query_params.get('course')
        if course_id:
            if not course_id.isdecimal() or len(course_id) > 18:
                raise ValidationError({'course': 'Invalid course.'})
            queryset = queryset.filter(course_id=int(course_id))
        if request.query_params.get('tag'):
            queryset = queryset.filter(tags__name=request.query_params['tag'].strip().lower())
        queryset, searching = apply_search(queryset, request.query_params.get('q', ''))
        ordering = request.query_params.get('sort', 'relevance' if searching else 'newest')
        if ordering == 'rating':
            queryset = queryset.order_by(F('average_rating').desc(nulls_last=True), '-rating_count', '-created_at', 'id')
        elif ordering == 'relevance' and searching:
            queryset = queryset.order_by('-relevance', '-created_at', 'id')
        elif ordering in ['newest', 'relevance']:
            queryset = queryset.order_by('-created_at', 'id')
        elif ordering == 'modified':
            queryset = queryset.order_by('-updated_at', 'id')
        elif ordering == 'title':
            queryset = queryset.order_by('title', 'id')
        elif ordering == 'size':
            queryset = queryset.order_by('-attachment__size_bytes', 'id')
        else:
            raise ValidationError({'sort': 'Invalid sort order.'})
        return self.get_paginated_response(self.get_serializer(self.paginate_queryset(queryset), many=True).data)

    def retrieve(self, request, pk=None):
        return Response(self.get_serializer(self.get_object()).data)

    def create(self, request):
        values = {key: request.data[key] for key in ['title', 'description', 'course_id', 'folder_id', 'visibility', 'tags'] if key in request.data}
        if isinstance(values.get('tags'), str):
            try:
                values['tags'] = json.loads(values['tags'])
            except (ValueError, TypeError) as error:
                raise ValidationError({'tags': 'Use a JSON array of tag names.'}) from error
        incoming = ResourceInput(data=values)
        incoming.is_valid(raise_exception=True)
        upload = request.FILES.get('file')
        if upload is None:
            raise ValidationError({'file': 'A PDF, Markdown, or plain text file is required.'})
        resource = create_resource(request.user, dict(incoming.validated_data), upload)
        return Response(self.get_serializer(self.get_queryset().get(pk=resource.pk)).data, status=201)

    @action(detail=False, methods=['post'], url_path='text')
    def create_text(self, request):
        payload = request.data.copy()
        values = {key: payload.get(key) for key in ['title', 'description', 'course_id', 'folder_id', 'visibility', 'tags'] if key in payload}
        if isinstance(values.get('tags'), str):
            try:
                values['tags'] = json.loads(values['tags'])
            except (ValueError, TypeError) as error:
                raise ValidationError({'tags': 'Use a JSON array of tag names.'}) from error
        incoming = ResourceInput(data=values)
        incoming.is_valid(raise_exception=True)
        filename = payload.get('filename')
        if not isinstance(filename, str) or not filename.strip():
            raise ValidationError({'filename': 'A filename is required.'})
        content = payload.get('content', '')
        resource = create_text_resource(request.user, dict(incoming.validated_data), filename, content)
        return Response(self.get_serializer(self.get_queryset().get(pk=resource.pk)).data, status=201)

    def partial_update(self, request, pk=None):
        unknown = set(request.data) - {'title', 'description', 'course_id', 'folder_id', 'visibility', 'tags'}
        if unknown:
            raise ValidationError('Only metadata can be edited here; use the content endpoint for text files.')
        incoming = ResourceInput(data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        with transaction.atomic():
            lock_owner(request.user)
            resource = locked_resource(request.user, pk)
            if resource.owner_id != request.user.pk:
                raise PermissionDenied()
            update_resource(resource, dict(incoming.validated_data))
        return Response(self.get_serializer(self.get_queryset().get(pk=pk)).data)

    def destroy(self, request, pk=None):
        with transaction.atomic():
            lock_owner(request.user)
            resource = locked_resource(request.user, pk)
            if resource.owner_id != request.user.pk:
                raise PermissionDenied()
            delete_resource(resource)
        return Response(status=204)

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        class BulkInput(serializers.Serializer):
            action = serializers.ChoiceField(choices=['move', 'delete'])
            ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=100)
            folder_id = serializers.UUIDField(allow_null=True, required=False)

        incoming = BulkInput(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        if set(request.data) - {'action', 'ids', 'folder_id'} or len(set(values['ids'])) != len(values['ids']):
            raise ValidationError('Submit unique file IDs and only the supported fields.')
        if values['action'] == 'move' and 'folder_id' not in values:
            raise ValidationError({'folder_id': 'Specify a folder or null for Unfiled.'})
        with transaction.atomic():
            lock_owner(request.user)
            folder = owned_folder(request.user, values.get('folder_id')) if values['action'] == 'move' else None
            rows = list(Resource.objects.filter(owner=request.user, pk__in=values['ids']).select_related('attachment').select_for_update(of=('self',)).order_by('pk'))
            if len(rows) != len(values['ids']):
                raise Http404('One or more files are unavailable. Nothing was changed.')
            if values['action'] == 'move':
                Resource.objects.filter(pk__in=values['ids']).update(folder=folder, updated_at=timezone.now())
            else:
                for resource in rows:
                    delete_resource(resource)
        return Response({'action': values['action'], 'processed': len(rows)})

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        resource = self.get_object()
        try:
            handle = storage_path(resource.attachment.storage_key).open('rb')
        except FileNotFoundError as error:
            raise Http404('File is temporarily unavailable.') from error
        preview = request.query_params.get('preview') == '1' and resource.attachment.file_kind == 'pdf'
        response = FileResponse(handle, as_attachment=not preview, filename=resource.attachment.original_name, content_type=resource.attachment.media_type)
        response['Content-Security-Policy'] = "sandbox; default-src 'none'" if preview else "sandbox; default-src 'none'"
        if preview:
            response['X-Frame-Options'] = 'SAMEORIGIN'
        return response

    @action(detail=True, methods=['get', 'put'])
    def content(self, request, pk=None):
        resource = self.get_object()
        if resource.attachment.file_kind not in {'markdown', 'text'}:
            raise ValidationError({'content': 'Only Markdown and plain text files have editable content.'})
        if request.method == 'PUT' and resource.owner_id != request.user.pk:
            raise PermissionDenied('Only the owner can edit this file.')
        try:
            path = storage_path(resource.attachment.storage_key)
            content = path.read_text(encoding='utf-8')
        except (FileNotFoundError, UnicodeDecodeError) as error:
            raise Http404('Text content is temporarily unavailable.') from error
        if request.method == 'GET':
            return Response({'content': content})
        if set(request.data) != {'content'}:
            raise ValidationError({'content': 'Submit only the text content.'})
        save_text_content(resource, request.data['content'])
        return Response({'content': request.data['content']})

    @action(detail=True, methods=['get', 'put'], url_path='members')
    def members(self, request, pk=None):
        resource = get_object_or_404(Resource.objects.filter(owner=request.user), pk=pk)
        if request.method == 'GET':
            rows = resource.members.select_related('user__profile').order_by('user__username')
            return Response([{
                'id': row.user_id,
                'username': row.user.username,
                'display_name': getattr(row.user.profile, 'display_name', '') if hasattr(row.user, 'profile') else '',
                'avatar_url': f'/api/profile/avatar/?user_id={row.user_id}' if getattr(row.user, 'profile', None) and row.user.profile.avatar_key else None,
                'created_at': row.created_at,
            } for row in rows])
        ids = request.data.get('user_ids')
        if not isinstance(ids, list) or len(ids) > 100 or any(type(value) is not int for value in ids) or len(set(ids)) != len(ids):
            raise ValidationError({'user_ids': 'Submit a unique list of member IDs.'})
        if request.user.pk in ids:
            raise ValidationError({'user_ids': 'The owner is always included and should not be added.'})
        users = list(get_user_model().objects.filter(pk__in=ids, is_active=True))
        if len(users) != len(ids):
            raise ValidationError({'user_ids': 'One or more members are unavailable.'})
        with transaction.atomic():
            ResourceMember.objects.filter(resource=resource).exclude(user_id__in=ids).delete()
            existing = set(ResourceMember.objects.filter(resource=resource, user_id__in=ids).values_list('user_id', flat=True))
            ResourceMember.objects.bulk_create([
                ResourceMember(resource=resource, user=user, granted_by=request.user)
                for user in users if user.pk not in existing
            ])
        return Response({'user_ids': ids})

    @action(detail=True, methods=['delete'], url_path=r'members/(?P<user_id>[0-9]+)')
    def remove_member(self, request, pk=None, user_id=None):
        resource = get_object_or_404(Resource.objects.filter(owner=request.user), pk=pk)
        deleted, unused = ResourceMember.objects.filter(resource=resource, user_id=user_id).delete()
        if not deleted:
            raise Http404('Member is not assigned to this resource.')
        return Response(status=204)

    @action(detail=True, methods=['put', 'delete'])
    def bookmark(self, request, pk=None):
        with transaction.atomic():
            resource = locked_resource(request.user, pk)
            if request.method == 'PUT':
                Bookmark.objects.get_or_create(user=request.user, resource=resource)
            else:
                Bookmark.objects.filter(user=request.user, resource=resource).delete()
        return Response(status=204)

    @action(detail=True, methods=['put', 'delete'])
    def rating(self, request, pk=None):
        with transaction.atomic():
            resource = locked_resource(request.user, pk)
            if resource.owner_id == request.user.pk or resource.visibility not in {'public', 'restricted'} or resource.is_blocked:
                raise PermissionDenied('Only other students can rate shared resources.')
            if request.method == 'DELETE':
                Rating.objects.filter(user=request.user, resource=resource).delete()
            else:
                score = request.data.get('score')
                if type(score) is not int or not 1 <= score <= 5:
                    raise ValidationError({'score': 'Choose an integer from 1 to 5.'})
                Rating.objects.update_or_create(user=request.user, resource=resource, defaults={'score': score})
        return Response(status=204)

    @action(detail=True, methods=['get', 'post'])
    def comments(self, request, pk=None):
        if request.method == 'GET':
            resource = self.get_object()
            rows = resource.comments.select_related('author__profile').all()
            return self.get_paginated_response(CommentOutput(self.paginate_queryset(rows), many=True, context={'request': request}).data)
        incoming = CommentOutput(data=request.data, context={'request': request})
        incoming.is_valid(raise_exception=True)
        with transaction.atomic():
            resource = locked_resource(request.user, pk)
            if resource.visibility not in {'public', 'restricted'} or resource.is_blocked:
                raise PermissionDenied('Comments are available on shared resources only.')
            comment = incoming.save(resource=resource, author=request.user)
        return Response(CommentOutput(comment, context={'request': request}).data, status=201)


class CommentView(APIView):
    def mutate(self, request, resource_id, comment_id):
        with transaction.atomic():
            resource = locked_resource(request.user, resource_id)
            comment = get_object_or_404(Comment, pk=comment_id, resource=resource, author=request.user)
            if request.method == 'DELETE':
                comment.delete()
                return Response(status=204)
            incoming = CommentOutput(comment, data=request.data, partial=True, context={'request': request})
            incoming.is_valid(raise_exception=True)
            incoming.save()
            return Response(incoming.data)

    def patch(self, request, resource_id, comment_id):
        return self.mutate(request, resource_id, comment_id)

    def delete(self, request, resource_id, comment_id):
        return self.mutate(request, resource_id, comment_id)


class BookmarkView(APIView):
    def get(self, request):
        available, searching = apply_search(resource_queryset(request.user), request.query_params.get('q', ''))
        tag = request.query_params.get('tag', '').strip().lower()
        if tag:
            available = available.filter(tags__name=tag)
        queryset = Bookmark.objects.filter(user=request.user).order_by('-created_at', '-id')
        if searching or tag:
            queryset = queryset.filter(resource_id__in=available.values('pk'))
        ordering = request.query_params.get('sort', 'saved')
        fields = {'newest': 'created_at', 'rating': 'average_rating', 'title': 'title'}
        if ordering == 'relevance' and searching:
            fields['relevance'] = 'relevance'
        if ordering in fields:
            value = available.filter(pk=OuterRef('resource_id')).values(fields[ordering])[:1]
            queryset = queryset.annotate(sort_value=Subquery(value)).order_by(
                F('sort_value').asc(nulls_last=True) if ordering == 'title' else F('sort_value').desc(nulls_last=True),
                '-created_at', '-id',
            )
        elif ordering not in {'saved', 'relevance'}:
            raise ValidationError({'sort': 'Invalid bookmark sort order.'})
        paginator = LibraryPagination()
        rows = paginator.paginate_queryset(queryset, request)
        visible = {resource.pk: resource for resource in available.filter(pk__in=[row.resource_id for row in rows if row.resource_id])}
        results = []
        for row in rows:
            resource = visible.get(row.resource_id)
            item = {'id': row.pk, 'available': resource is not None}
            if resource:
                item['resource'] = ResourceOutput(resource, context={'request': request}).data
            results.append(item)
        return paginator.get_paginated_response(results)


class BookmarkDeleteView(APIView):
    def delete(self, request, pk):
        get_object_or_404(Bookmark, pk=pk, user=request.user).delete()
        return Response(status=204)
