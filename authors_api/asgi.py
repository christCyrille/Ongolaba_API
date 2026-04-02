import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.middleware import BaseMiddleware
from core_apps.chat.middleware import SessionAuthMiddleware
import core_apps.chat.routing

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'authors_api.settings')

django_asgi_app = get_asgi_application()

from django.conf import settings

class OriginValidatorMiddleware(BaseMiddleware):
    """
    Valide l'Origin des connexions WebSocket.
    Remplace AllowedHostsOriginValidator en autorisant
    explicitement les origines HTTPS de production.
    Protège contre les attaques CSWSH.
    """
    ALLOWED_ORIGINS = None

    def get_allowed_origins(self):
        if self.ALLOWED_ORIGINS is None:
            # Construire depuis CSRF_TRUSTED_ORIGINS + localhost dev
            origins = set(settings.CSRF_TRUSTED_ORIGINS)
            if settings.DEBUG:
                origins.update([
                    'http://localhost:3005',
                    'http://localhost:3000',
                    'http://127.0.0.1:3005',
                ])
            return origins
        return self.ALLOWED_ORIGINS

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'websocket':
            headers = dict(scope.get('headers', []))
            origin  = headers.get(b'origin', b'').decode('utf-8', errors='ignore')

            allowed = self.get_allowed_origins()

            if origin and origin not in allowed:
                # Rejeter silencieusement — pas de log pour éviter le bruit
                await send({'type': 'websocket.close', 'code': 4403})
                return

        return await super().__call__(scope, receive, send)


application = ProtocolTypeRouter({
    'http': django_asgi_app,
    'websocket': OriginValidatorMiddleware(
        SessionAuthMiddleware(
            URLRouter(core_apps.chat.routing.websocket_urlpatterns)
        )
    ),
})

