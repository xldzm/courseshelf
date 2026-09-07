from django.contrib.admin.models import ADDITION, DELETION
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from .audit import audit
from .capabilities import capabilities
from .models import Comment, Invitation, Resource
from .organization import Conflict
from .pagination import LibraryPagination
from .serializers import CommentOutput, ResourceOutput
from .services import issue_invitation, storage_path
from .views import resource_queryset


def invitation_info(invitation):
    status = 'used' if invitation.used_at else 'revoked' if invitation.revoked_at else 'expired' if invitation.expires_at <= timezone.now() else 'available'
    return {
        'id': str(invitation.pk), 'status': status, 'created_at': invitation.created_at,
        'expires_at': invitation.expires_at, 'used_at': invitation.used_at, 'revoked_at': invitation.revoked_at,
        'created_by': invitation.created_by.username, 'used_by': invitation.used_by.username if invitation.used_by_id else None,
    }


def account_info(user):
    profile = getattr(user, 'profile', None)
    return {
        'id': user.pk, 'username': user.username, 'display_name': profile.display_name if profile else '',
        'is_active': user.is_active, 'is_staff': user.is_staff, 'is_superuser': user.is_superuser,
        'date_joined': user.date_joined,
    }


class ManagementViewSet(viewsets.GenericViewSet):
    pagination_class = LibraryPagination
    capability = ''

    def check_permissions(self, request):
        super().check_permissions(request)
        if not capabilities(request.user).get(self.capability):
            raise PermissionDenied('You do not have permission to use this management area.')


class InvitationManagement(ManagementViewSet):
    capability = 'manage_invitations'

    def list(self, request):
        queryset = Invitation.objects.select_related('created_by', 'used_by').order_by('-created_at', 'id')
        status = request.query_params.get('status', '')
        current = timezone.now()
        filters = {
            'available': Q(used_at__isnull=True, revoked_at__isnull=True, expires_at__gt=current),
            'used': Q(used_at__isnull=False),
            'revoked': Q(used_at__isnull=True, revoked_at__isnull=False),
            'expired': Q(used_at__isnull=True, revoked_at__isnull=True, expires_at__lte=current),
        }
        if status:
            if status not in filters:
                raise ValidationError({'status': 'Invalid invitation status.'})
            queryset = queryset.filter(filters[status])
        query = request.query_params.get('q', '')[:150].strip()
        if query:
            queryset = queryset.filter(Q(created_by__username__icontains=query) | Q(used_by__username__icontains=query))
        return self.get_paginated_response([invitation_info(item) for item in self.paginate_queryset(queryset)])

    def create(self, request):
        if request.data:
            raise ValidationError('Invitations use the fixed single-use, seven-day policy.')
        with transaction.atomic():
            invitation, token = issue_invitation(request.user)
            audit(request.user, invitation, 'issue_invitation', ADDITION)
        return Response({**invitation_info(invitation), 'invitation': token}, status=201)

    @action(detail=True, methods=['post'])
    def revoke(self, request, pk=None):
        with transaction.atomic():
            invitation = get_object_or_404(Invitation.objects.select_for_update(), pk=pk)
            if invitation.used_at or invitation.expires_at <= timezone.now():
                raise Conflict('Only unused, unexpired invitations can be revoked.')
            if not invitation.revoked_at:
                invitation.revoked_at = timezone.now()
                invitation.save(update_fields=['revoked_at'])
                audit(request.user, invitation, 'revoke_invitation')
        return Response(invitation_info(invitation))


class UserManagement(ManagementViewSet):
    capability = 'manage_users'

    def list(self, request):
        queryset = get_user_model().objects.select_related('profile').order_by('-date_joined', 'id')
        query = request.query_params.get('q', '')[:150].strip()
        if query:
            queryset = queryset.filter(Q(username__icontains=query) | Q(profile__display_name__icontains=query))
        status = request.query_params.get('status', '')
        if status not in {'', 'active', 'inactive'}:
            raise ValidationError({'status': 'Choose active or inactive.'})
        if status:
            queryset = queryset.filter(is_active=status == 'active')
        return self.get_paginated_response([account_info(item) for item in self.paginate_queryset(queryset)])

    def partial_update(self, request, pk=None):
        if set(request.data) != {'is_active'} or type(request.data['is_active']) is not bool:
            raise ValidationError('Only a boolean is_active can be changed here.')
        with transaction.atomic():
            user = get_object_or_404(get_user_model().objects.select_for_update(), pk=pk)
            if user.pk == request.user.pk or user.is_staff or user.is_superuser:
                raise PermissionDenied('Your own account and administrator accounts are protected.')
            if user.is_active != request.data['is_active']:
                previous = user.is_active
                user.is_active = request.data['is_active']
                user.save(update_fields=['is_active'])
                if not user.is_active:
                    session_keys = [session.session_key for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator() if session.get_decoded().get('_auth_user_id') == str(user.pk)]
                    Session.objects.filter(session_key__in=session_keys).delete()
                audit(request.user, user, 'set_account_active', previous=previous, current=user.is_active)
        return Response(account_info(user))


class ContentManagement(ManagementViewSet):
    capability = 'moderate_content'
    serializer_class = ResourceOutput

    def get_queryset(self):
        visible = Resource.objects.filter(visibility='public').select_related('owner__profile', 'course', 'attachment', 'extraction_job').prefetch_related('tags')
        return resource_queryset(self.request.user, base=visible)

    def get_serializer_context(self):
        return {**super().get_serializer_context(), 'moderation': True}

    def list(self, request):
        queryset = self.get_queryset().order_by('-updated_at', 'id')
        query = request.query_params.get('q', '')[:200].strip()
        if query:
            queryset = queryset.filter(Q(title__icontains=query) | Q(owner__username__icontains=query))
        status = request.query_params.get('status', '')
        if status not in {'', 'visible', 'blocked'}:
            raise ValidationError({'status': 'Choose visible or blocked.'})
        if status:
            queryset = queryset.filter(is_blocked=status == 'blocked')
        return self.get_paginated_response(self.get_serializer(self.paginate_queryset(queryset), many=True).data)

    def retrieve(self, request, pk=None):
        return Response(self.get_serializer(self.get_object()).data)

    def partial_update(self, request, pk=None):
        if set(request.data) != {'is_blocked'} or type(request.data['is_blocked']) is not bool:
            raise ValidationError('Only a boolean is_blocked can be changed here.')
        with transaction.atomic():
            resource = get_object_or_404(Resource.objects.select_for_update(), pk=pk, visibility='public')
            previous = resource.is_blocked
            resource.is_blocked = request.data['is_blocked']
            resource.save(update_fields=['is_blocked', 'updated_at'])
            if previous != resource.is_blocked:
                audit(request.user, resource, 'set_content_blocked', previous=previous, current=resource.is_blocked)
            result = self.get_serializer(self.get_queryset().get(pk=pk)).data
        return Response(result)

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        resource = self.get_object()
        try:
            handle = storage_path(resource.attachment.storage_key).open('rb')
        except FileNotFoundError as error:
            raise Http404('File is temporarily unavailable.') from error
        response = FileResponse(handle, as_attachment=True, filename=resource.attachment.original_name, content_type=resource.attachment.media_type)
        response['Content-Security-Policy'] = "sandbox; default-src 'none'"
        return response

    @action(detail=True, methods=['get'])
    def comments(self, request, pk=None):
        resource = self.get_object()
        rows = resource.comments.select_related('author__profile').all()
        return self.get_paginated_response(CommentOutput(self.paginate_queryset(rows), many=True, context={'request': request}).data)


class CommentManagement(ManagementViewSet):
    capability = 'moderate_content'

    def destroy(self, request, pk=None):
        reference = get_object_or_404(Comment.objects.only('resource_id'), pk=pk, resource__visibility='public')
        with transaction.atomic():
            get_object_or_404(Resource.objects.select_for_update(), pk=reference.resource_id, visibility='public')
            comment = get_object_or_404(Comment, pk=pk, resource_id=reference.resource_id)
            audit(request.user, comment, 'delete_shared_comment', DELETION)
            comment.delete()
        return Response(status=204)
