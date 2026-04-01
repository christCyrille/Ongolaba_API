"""
Middlewares - Ghost.io
- AntiSpamMiddleware : Rate limiting HTTP
- SessionAuthMiddleware : Attache la session Django aux WebSockets
"""

import re
import logging
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from channels.middleware import BaseMiddleware
from channels.db import database_sync_to_async
from django.contrib.sessions.backends.db import SessionStore

logger = logging.getLogger('chat')


class AntiSpamMiddleware:
    """
    Rate limiting HTTP global.
    Limite les requêtes POST (envoi de messages, uploads) par IP.
    """

    RATE_LIMIT = 60   # requêtes
    WINDOW = 60       # secondes

    def __init__(self, get_response):
        self.get_response = get_response
        self._excluded_paths = ['/admin/', '/static/', '/media/']

    def __call__(self, request):
        # Appliquer uniquement sur les POST vers l'API
        if request.method == 'POST' and request.path.startswith('/api/'):
            if not self._is_excluded(request.path):
                if not self._check_rate(request):
                    return JsonResponse(
                        {'error': 'Trop de requêtes. Attendez un moment.'},
                        status=429
                    )
        return self.get_response(request)

    def _is_excluded(self, path):
        return any(path.startswith(p) for p in self._excluded_paths)

    def _check_rate(self, request):
        ip = self._get_client_ip(request)
        key = f'http_ratelimit:{ip}'
        
        # incr() est atomique et plus performant
        try:
            count = cache.incr(key)
        except ValueError:
            # La clé n'existe pas encore
            cache.set(key, 1, timeout=self.WINDOW)
            count = 1
            
        return count <= self.RATE_LIMIT

    def _get_client_ip(self, request):
        x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded:
            return x_forwarded.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', '0.0.0.0')


class BannedWordsMiddleware:
    """
    Filtre de contenu sur les requêtes POST contenant du texte.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        banned = settings.GHOSTIO.get('BANNED_WORDS', [])
        if banned:
            self._pattern = re.compile(
                '|'.join(re.escape(w) for w in banned),
                re.IGNORECASE
            )
        else:
            self._pattern = None

    def __call__(self, request):
        return self.get_response(request)

    def filter_text(self, text):
        if self._pattern:
            return self._pattern.sub(lambda m: '*' * len(m.group()), text)
        return text


class SessionAuthMiddleware(BaseMiddleware):
    """
    Middleware ASGI qui injecte la session Django dans le scope WebSocket.
    Permet d'identifier anonymement chaque connexion via l'ID de session.
    """

    async def __call__(self, scope, receive, send):
        session_key = self._get_session_key(scope)
        session = await self._load_session(session_key)  # dict simple désormais

        scope['session'] = session
        # ✅ .get() sur un dict — pas d'accès DB
        scope['session_id'] = session.get('session_id', session_key or 'anonymous')

        return await super().__call__(scope, receive, send)

    def _get_session_key(self, scope):
        """Extrait la clé de session depuis les cookies du WebSocket."""
        headers = dict(scope.get('headers', []))
        cookie_name = getattr(settings, 'SESSION_COOKIE_NAME', 'sessionid')
        cookie_header = headers.get(b'cookie', b'').decode('utf-8', errors='ignore')
        cookies = {}
        for part in cookie_header.split(';'):
            part = part.strip()
            if '=' in part:
                name, _, value = part.partition('=')
                cookies[name.strip()] = value.strip()
        return cookies.get(cookie_name)

    @database_sync_to_async
    def _load_session(self, session_key):
        """Charge la session Django depuis la base de données."""
        if session_key:
            try:
                session = SessionStore(session_key)
                session.load()
                # ✅ Retourner un dict simple, pas l'objet SessionStore
                return dict(session)
            except Exception:
                pass
        return {}
