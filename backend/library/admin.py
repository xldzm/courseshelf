from django.contrib import admin
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import Comment, Course, Invitation, Resource


admin.site.site_header = 'CourseShelf administration'
admin.site.site_title = 'CourseShelf'


def maintenance_permission(request):
    return request.user.is_active and request.user.is_superuser


admin.site.has_permission = maintenance_permission


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'is_active']
    search_fields = ['code', 'name']
    list_filter = ['is_active']


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ['id', 'created_by', 'expires_at', 'used_by', 'revoked_at']
    fields = ['id', 'created_by', 'expires_at', 'used_by', 'used_at', 'revoked_at']
    readonly_fields = fields
    actions = ['revoke']

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description='Revoke selected invitations')
    def revoke(self, request, queryset):
        queryset.filter(used_at__isnull=True).update(revoked_at=timezone.now())


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ['title', 'owner', 'course', 'visibility', 'is_blocked']
    fields = ['title', 'owner', 'course', 'visibility', 'is_blocked']
    readonly_fields = fields
    search_fields = ['title', 'course__code']
    list_filter = ['is_blocked', 'course']
    actions = ['block', 'unblock']

    def get_queryset(self, request):
        return super().get_queryset(request).filter(Q(visibility='public') | Q(owner=request.user)).select_related('owner', 'course')

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def set_blocked(self, queryset, blocked):
        with transaction.atomic():
            for resource in queryset.select_for_update(of=('self',)).order_by('pk'):
                resource.is_blocked = blocked
                resource.save(update_fields=['is_blocked', 'updated_at'])

    @admin.action(description='Block selected shared resources')
    def block(self, request, queryset):
        self.set_blocked(queryset, True)

    @admin.action(description='Unblock selected resources')
    def unblock(self, request, queryset):
        self.set_blocked(queryset, False)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ['author', 'resource', 'created_at']
    fields = ['author', 'resource', 'body', 'created_at']
    readonly_fields = fields

    def get_queryset(self, request):
        return super().get_queryset(request).filter(resource__visibility='public').select_related('resource', 'author')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
