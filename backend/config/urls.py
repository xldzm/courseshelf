from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from library import views
from library.folder_views import FolderViewSet
from library.management_api import CommentManagement, ContentManagement, InvitationManagement, UserManagement


router = DefaultRouter()
router.register('courses', views.CourseViewSet)
router.register('resources', views.ResourceViewSet, basename='resource')
router.register('folders', FolderViewSet, basename='folder')
router.register('manage/invitations', InvitationManagement, basename='manage-invitation')
router.register('manage/users', UserManagement, basename='manage-user')
router.register('manage/resources', ContentManagement, basename='manage-resource')
router.register('manage/comments', CommentManagement, basename='manage-comment')
urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/health/', lambda request: JsonResponse({'status': 'ok'})),
    path('api/session/', views.SessionView.as_view()),
    path('api/login/', views.LoginView.as_view()),
    path('api/register/', views.RegisterView.as_view()),
    path('api/logout/', views.LogoutView.as_view()),
    path('api/profile/', views.ProfileView.as_view()),
    path('api/profile/avatar/', views.ProfileAvatarView.as_view()),
    path('api/users/search/', views.UserSearchView.as_view()),
    path('api/file-types/', views.FileTypesView.as_view()),
    path('api/password/', views.PasswordChangeView.as_view()),
    path('api/invitations/', views.InviteView.as_view()),
    path('api/tags/', views.TagView.as_view()),
    path('api/bookmarks/', views.BookmarkView.as_view()),
    path('api/bookmarks/<int:pk>/', views.BookmarkDeleteView.as_view()),
    path('api/resources/<uuid:resource_id>/comments/<int:comment_id>/', views.CommentView.as_view()),
    path('api/', include(router.urls)),
]
