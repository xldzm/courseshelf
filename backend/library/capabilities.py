CAPABILITY_PERMISSIONS = {
    'manage_invitations': ('library.view_invitation', 'library.add_invitation', 'library.change_invitation'),
    'manage_users': ('auth.view_user', 'auth.change_user'),
    'moderate_content': ('library.view_resource', 'library.change_resource', 'library.view_comment', 'library.delete_comment'),
}


def capabilities(user):
    enabled = user.is_authenticated and user.is_active and user.is_staff
    return {
        **{name: bool(enabled and user.has_perms(permissions)) for name, permissions in CAPABILITY_PERMISSIONS.items()},
        'technical_admin': bool(enabled and user.is_superuser),
    }
