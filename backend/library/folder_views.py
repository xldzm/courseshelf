from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, OuterRef
from rest_framework import serializers, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from .models import Folder
from .organization import Conflict, ancestors, lock_owner, normalize_folder_name, owned_folder, subtree
from .pagination import LibraryPagination


class FolderInput(serializers.Serializer):
    name = serializers.CharField(max_length=80)
    parent_id = serializers.UUIDField(allow_null=True, required=False)

    def validate_name(self, value):
        return normalize_folder_name(value)


class FolderOutput(serializers.ModelSerializer):
    has_children = serializers.BooleanField(read_only=True)
    file_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Folder
        fields = ['id', 'name', 'parent_id', 'created_at', 'updated_at', 'has_children', 'file_count']


class FolderViewSet(viewsets.GenericViewSet):
    serializer_class = FolderOutput
    pagination_class = LibraryPagination

    def get_queryset(self):
        return Folder.objects.filter(owner=self.request.user).annotate(
            has_children=Exists(Folder.objects.filter(parent_id=OuterRef('pk'))),
            file_count=Count('resources'),
        ).order_by('name', 'id')

    def list(self, request):
        parent = request.query_params.get('parent_id')
        parent_id = serializers.UUIDField().run_validation(parent) if parent else None
        owned_folder(request.user, parent_id)
        rows = self.get_queryset().filter(parent_id=parent_id)
        return self.get_paginated_response(self.get_serializer(self.paginate_queryset(rows), many=True).data)

    def retrieve(self, request, pk=None):
        folder = self.get_object()
        result = self.get_serializer(folder).data
        result['ancestors'] = [{'id': str(item.pk), 'name': item.name} for item in ancestors(request.user, folder)]
        return Response(result)

    def write(self, request, pk=None):
        if set(request.data) - {'name', 'parent_id'}:
            raise ValidationError('Only name and parent_id can be edited.')
        incoming = FolderInput(data=request.data, partial=pk is not None)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        try:
            with transaction.atomic():
                lock_owner(request.user)
                folder = get_object_or_404(Folder, owner=request.user, pk=pk) if pk else None
                parent_id = values.get('parent_id', folder.parent_id if folder else None)
                parent = owned_folder(request.user, parent_id)
                parent_depth = len(ancestors(request.user, parent))
                identifiers, height = subtree(request.user, folder.pk) if folder else (set(), 1)
                if parent_id in identifiers:
                    raise Conflict('A folder cannot be moved into itself or its descendants.')
                if parent_depth + height > 5:
                    raise Conflict('Folders can be nested at most five levels deep.')
                if folder:
                    folder.name = values.get('name', folder.name)
                    folder.parent = parent
                    folder.save(update_fields=['name', 'parent', 'updated_at'])
                else:
                    folder = Folder.objects.create(owner=request.user, parent=parent, name=values['name'])
        except IntegrityError as error:
            raise Conflict('A folder with this name already exists in that location.') from error
        return Response(self.get_serializer(self.get_queryset().get(pk=folder.pk)).data, status=200 if pk else 201)

    def create(self, request):
        return self.write(request)

    def partial_update(self, request, pk=None):
        return self.write(request, pk)

    def destroy(self, request, pk=None):
        with transaction.atomic():
            lock_owner(request.user)
            folder = get_object_or_404(Folder, owner=request.user, pk=pk)
            if folder.children.exists() or folder.resources.exists():
                raise Conflict('Only empty folders can be deleted. Move the contents first.')
            folder.delete()
        return Response(status=204)
