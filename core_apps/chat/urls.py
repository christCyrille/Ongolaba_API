# core_apps/chat/urls.py
from django.urls import path
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'rooms', views.RoomViewSet, basename='rooms')
router.register(r'messages', views.MessageViewSet, basename='messages')

urlpatterns = [
    # Identity
    path('identity/', views.IdentityView.as_view(), name='api_identity_list'),
    path('identity/regenerate/', views.IdentityView.as_view(), name='api_identity_regenerate'),

    # Media
    path('media/upload/', views.MediaUploadView.as_view(), name='api_media_upload_create'),

    # Presence
    path('presence/', views.OnlineCountView.as_view(), name='api_presence_list'),

    # Router (rooms + messages)
    *router.urls,

        # Presence
    path('contact/', views.ContactView.as_view(), name='Contact'),

        path('driver/profile/',   views.DriverProfileView.as_view(),   name='driver-profile'),
    path('driver/documents/', views.DriverDocumentsView.as_view(), name='driver-documents'),
    path('session/delete/', views.DeleteSessionView.as_view(), name='session-delete'),
]