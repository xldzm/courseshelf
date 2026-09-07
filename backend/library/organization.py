import unicodedata

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import APIException, ValidationError

from .models import Folder


class Conflict(APIException):
    status_code = 409
    default_detail = 'This operation conflicts with the current state. Refresh and try again.'


def lock_owner(user):
    return get_object_or_404(get_user_model().objects.select_for_update(), pk=user.pk, is_active=True)


def owned_folder(user, identifier):
    if identifier is None:
        return None
    return get_object_or_404(Folder, owner=user, pk=identifier)


def normalize_folder_name(value):
    value = unicodedata.normalize('NFKC', value).strip()
    if not value or len(value) > 80 or value in {'.', '..'} or any(character in '/\\' or unicodedata.category(character).startswith('C') for character in value):
        raise ValidationError('Use 1–80 characters without slashes or control characters.')
    return value


def ancestors(user, folder):
    result = []
    visited = set()
    current = folder
    while current:
        if current.pk in visited or len(result) >= 5:
            raise Conflict('The directory tree is inconsistent.')
        visited.add(current.pk)
        result.append(current)
        current = owned_folder(user, current.parent_id)
    return list(reversed(result))


def subtree(user, identifier):
    identifiers = {identifier}
    frontier = {identifier}
    height = 1
    while frontier:
        children = set(Folder.objects.filter(owner=user, parent_id__in=frontier).values_list('id', flat=True))
        if children & identifiers:
            raise Conflict('The directory tree is inconsistent.')
        if not children:
            break
        identifiers.update(children)
        frontier = children
        height += 1
        if height > 5:
            raise Conflict('Folders can be nested at most five levels deep.')
    return identifiers, height
