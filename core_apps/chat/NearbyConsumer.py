"""
NearbyConsumer — WebSocket pour la carte de proximité
Gère la diffusion des positions en temps réel entre utilisateurs proches
"""

import json
import math
import logging
from channels.generic.websocket import AsyncWebsocketConsumer
from django.core.cache import cache

logger = logging.getLogger('chat')

NEARBY_TTL = 60          # Expiration de la position en cache (secondes)
NEARBY_PREFIX = 'nearby:'  # Préfixe Redis


def haversine_km(lat1, lng1, lat2, lng2):
    """Distance en km entre deux coordonnées GPS."""
    R = 6371
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (math.sin(d_lat / 2) ** 2
         + math.cos(math.radians(lat1))
         * math.cos(math.radians(lat2))
         * math.sin(d_lng / 2) ** 2)
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class NearbyConsumer(AsyncWebsocketConsumer):
    """
    Consumer WebSocket pour la carte de proximité.

    Protocole client → serveur :
      { type: "update_position", lat, lng, accuracy, role, pseudo, emoji, color,
        session_id, radius_km }

    Protocole serveur → client :
      { type: "nearby_users", users: [...], total: N }
    """

    async def connect(self):
        self.session_id = self.scope.get('session_id', 'anonymous')
        await self.accept()
        logger.info(f'[Nearby] Connected: {self.session_id[:8]}')

    async def disconnect(self, close_code):
        # Supprimer la position du cache à la déconnexion
        cache.delete(f'{NEARBY_PREFIX}{self.session_id}')
        logger.info(f'[Nearby] Disconnected: {self.session_id[:8]}')

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        if data.get('type') == 'update_position':
            await self.handle_update_position(data)

    async def handle_update_position(self, data):
        """
        Met à jour la position de l'utilisateur en cache
        et retourne les utilisateurs à proximité.
        """
        try:
            lat       = float(data['lat'])
            lng       = float(data['lng'])
            accuracy  = float(data.get('accuracy', 100))
            role      = data.get('role', 'passenger')
            pseudo    = data.get('pseudo', 'Anonyme')
            emoji     = data.get('emoji', '👤')
            color     = data.get('color', '#888888')
            session_id = data.get('session_id', self.session_id)
            radius_km = float(data.get('radius_km', 10))
        except (KeyError, ValueError, TypeError):
            return

        # Stocker la position de cet utilisateur en cache Redis
        user_data = {
            'lat':        lat,
            'lng':        lng,
            'accuracy':   accuracy,
            'role':       role,
            'pseudo':     pseudo,
            'emoji':      emoji,
            'color':      color,
            'session_id': session_id,
        }
        cache.set(f'{NEARBY_PREFIX}{session_id}', user_data, timeout=NEARBY_TTL)

        # Récupérer tous les utilisateurs actifs et filtrer par distance
        nearby = await self._get_nearby_users(lat, lng, radius_km, session_id)

        await self.send(text_data=json.dumps({
            'type':  'nearby_users',
            'users': nearby,
            'total': len(nearby),
        }))

    async def _get_nearby_users(self, my_lat, my_lng, radius_km, my_session_id):
        """
        Récupère tous les utilisateurs dans le cache Redis
        et retourne ceux dans le rayon spécifié.

        Note : En production avec beaucoup d'utilisateurs, utiliser
        Redis GEORADIUS ou une structure spatiale dédiée.
        Pour notre cas (plateforme de mobilité locale), le scan
        de cache est suffisant.
        """
        from django.core.cache import cache as django_cache

        # Récupérer toutes les clés nearby:* (scan Redis)
        # En production Django, on utilise le backend cache configuré
        try:
            # Tentative avec redis-py direct si disponible
            from django_redis import get_redis_connection
            redis_conn = get_redis_connection("default")
            keys = redis_conn.keys(f'{NEARBY_PREFIX}*')
            keys = [k.decode('utf-8') if isinstance(k, bytes) else k for k in keys]
        except Exception:
            # Fallback : on ne peut pas scanner sans redis direct
            # Dans ce cas, retourner liste vide (à améliorer en prod)
            keys = []

        nearby = []
        for key in keys:
            try:
                user = django_cache.get(key)
                if not user:
                    continue

                # Exclure soi-même
                if user.get('session_id') == my_session_id:
                    continue

                dist = haversine_km(my_lat, my_lng, user['lat'], user['lng'])
                if dist <= radius_km:
                    nearby.append({
                        **user,
                        'distance_km': round(dist, 2),
                    })
            except Exception:
                continue

        # Trier par distance
        nearby.sort(key=lambda u: u.get('distance_km', 999))
        return nearby[:50]  # Max 50 utilisateurs affichés
