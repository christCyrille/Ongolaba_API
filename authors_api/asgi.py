import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from core_apps.chat.middleware import SessionAuthMiddleware
import core_apps.chat.routing

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'authors_api.settings')
django_asgi_app = get_asgi_application()

application = ProtocolTypeRouter({
    'http': django_asgi_app,
    # ✅ Sans AllowedHostsOriginValidator — géré par Nginx en prod
    'websocket': SessionAuthMiddleware(
        URLRouter(core_apps.chat.routing.websocket_urlpatterns)
    ),
})