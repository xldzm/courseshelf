from rest_framework import serializers

from .models import Comment, Course, Resource


class ResourceInput(serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False)
    description = serializers.CharField(max_length=2000, allow_blank=True, required=False)
    course_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    folder_id = serializers.UUIDField(required=False, allow_null=True)
    visibility = serializers.ChoiceField(choices=['private', 'public', 'restricted'], required=False)
    tags = serializers.ListField(child=serializers.CharField(max_length=50), max_length=10, required=False)

    def validate_tags(self, values):
        normalized = sorted(set(value.strip().lower() for value in values))
        if any(not value or len(value) > 50 for value in normalized):
            raise serializers.ValidationError('Tags must contain 1–50 characters after normalization.')
        return normalized


class ResourceOutput(serializers.ModelSerializer):
    folder_id = serializers.UUIDField(read_only=True, allow_null=True)
    owner = serializers.CharField(source='owner.username')
    owner_display_name = serializers.SerializerMethodField()
    is_owner = serializers.SerializerMethodField()
    course_code = serializers.CharField(source='course.code', allow_null=True)
    course_name = serializers.CharField(source='course.name', allow_null=True)
    tags = serializers.SlugRelatedField(many=True, read_only=True, slug_field='name')
    processing_status = serializers.CharField(source='extraction_job.status')
    processing_error = serializers.CharField(source='extraction_job.error_code')
    filename = serializers.CharField(source='attachment.original_name')
    file_kind = serializers.CharField(source='attachment.file_kind')
    mime_type = serializers.CharField(source='attachment.media_type')
    file_extension = serializers.CharField(source='attachment.file_extension')
    syntax_language = serializers.CharField(source='attachment.syntax_language')
    owner_avatar_url = serializers.SerializerMethodField()
    editable = serializers.SerializerMethodField()
    preview_available = serializers.SerializerMethodField()
    size_bytes = serializers.IntegerField(source='attachment.size_bytes')
    average_rating = serializers.FloatField(read_only=True, allow_null=True)
    rating_count = serializers.IntegerField(read_only=True)
    is_bookmarked = serializers.BooleanField(read_only=True)
    my_rating = serializers.IntegerField(read_only=True, allow_null=True)
    excerpt = serializers.CharField(read_only=True)

    class Meta:
        model = Resource
        fields = ['id', 'title', 'description', 'owner', 'owner_display_name', 'owner_avatar_url', 'is_owner', 'course_id', 'course_code', 'course_name', 'folder_id', 'visibility', 'is_blocked', 'tags', 'created_at', 'updated_at', 'processing_status', 'processing_error', 'filename', 'file_kind', 'mime_type', 'file_extension', 'syntax_language', 'editable', 'preview_available', 'size_bytes', 'average_rating', 'rating_count', 'is_bookmarked', 'my_rating', 'excerpt']

    def to_representation(self, instance):
        result = super().to_representation(instance)
        if not result['is_owner'] or self.context.get('moderation'):
            result.pop('folder_id', None)
        return result

    def get_owner_display_name(self, instance):
        profile = getattr(instance.owner, 'profile', None)
        return profile.display_name or instance.owner.username if profile else instance.owner.username

    def get_is_owner(self, instance):
        return instance.owner_id == self.context['request'].user.pk

    def get_owner_avatar_url(self, instance):
        profile = getattr(instance.owner, 'profile', None)
        return f'/api/profile/avatar/?user_id={instance.owner_id}' if profile and profile.avatar_key else None

    def get_editable(self, instance):
        return instance.attachment.file_kind in {'markdown', 'text'} and instance.owner_id == self.context['request'].user.pk

    def get_preview_available(self, instance):
        return instance.attachment.file_kind in {'pdf', 'markdown', 'text'}


class CourseOutput(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ['id', 'code', 'name', 'is_active']


class CommentOutput(serializers.ModelSerializer):
    author = serializers.CharField(source='author.username', read_only=True)
    author_display_name = serializers.SerializerMethodField()
    author_avatar_url = serializers.SerializerMethodField()
    is_author = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ['id', 'author', 'author_display_name', 'author_avatar_url', 'is_author', 'body', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_is_author(self, instance):
        return instance.author_id == self.context['request'].user.pk

    def get_author_display_name(self, instance):
        profile = getattr(instance.author, 'profile', None)
        return profile.display_name or instance.author.username if profile else instance.author.username

    def get_author_avatar_url(self, instance):
        profile = getattr(instance.author, 'profile', None)
        return f'/api/profile/avatar/?user_id={instance.author_id}' if profile and profile.avatar_key else None

    def validate_body(self, value):
        value = value.strip()
        if not value or len(value) > 2000:
            raise serializers.ValidationError('Enter between 1 and 2,000 characters.')
        return value
