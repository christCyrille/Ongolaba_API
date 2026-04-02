# core_apps/chat/routing.py
from django.urls import re_path
from . import consumers
from . import NearbyConsumer

websocket_urlpatterns = [
    # Chat en temps réel
    re_path(r'^ws/chat/(?P<room_slug>[\w-]+)/$', consumers.ChatConsumer.as_asgi()),

    # ✅ Carte de proximité
    re_path(r'^ws/nearby/$', NearbyConsumer.NearbyConsumer.as_asgi()),
]
