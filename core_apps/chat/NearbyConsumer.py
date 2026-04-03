"""
NearbyConsumer — WebSocket géolocalisation + contacts
Stocke position + infos de contact en cache Redis
"""

import json
import math
import logging
from channels.generic.websocket import AsyncWebsocketConsumer
from django.core.cache import cache

logger = logging.getLogger('chat')

NEARBY_TTL    = 90          # Secondes avant expiration (utilisateur inactif)
NEARBY_PREFIX = 'nearby_v2:'


def haversine_km(lat1, lng1, lat2, lng2):
    R = 6371
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (math.sin(d_lat/2)**2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
         * math.sin(d_lng/2)**2)
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))


class NearbyConsumer(AsyncWebsocketConsumer):

    async def connect(self):
        self.session_id = self.scope.get('session_id', 'anonymous')
        await self.accept()
        logger.info(f'[Nearby] Connected: {self.session_id[:8]}')

    async def disconnect(self, close_code):
        # Supprimer la position à la déconnexion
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
        try:
            lat       = float(data['lat'])
            lng       = float(data['lng'])
        except (KeyError, ValueError, TypeError):
            return

        share_position = data.get('share_position', True)
        if not share_position:
            # L'utilisateur a désactivé le partage → supprimer sa position
            cache.delete(f'{NEARBY_PREFIX}{self.session_id}')
            await self.send(text_data=json.dumps({
                'type': 'nearby_users', 'users': [], 'total': 0
            }))
            return

        session_id  = data.get('session_id', self.session_id)
        radius_km   = float(data.get('radius_km', 15))

        # ✅ Stocker position + infos de contact en cache
        user_data = {
            'lat':           lat,
            'lng':           float(data.get('lng', 0)),
            'accuracy':      float(data.get('accuracy', 100)),
            'role':          str(data.get('role', 'passenger'))[:20],
            'pseudo':        str(data.get('pseudo', 'Anonyme'))[:50],
            'emoji':         str(data.get('emoji', '👤'))[:10],
            'color':         str(data.get('color', '#888888'))[:10],
            'session_id':    session_id[:64],
            # Infos de contact
            'name':          str(data.get('name', ''))[:60],
            'phone':         str(data.get('phone', ''))[:20],
            'whatsapp':      str(data.get('whatsapp', ''))[:20],
            'description':   str(data.get('description', ''))[:150],
            'share_contact': bool(data.get('share_contact', True)),
        }

        # Ne pas stocker les infos sensibles si share_contact = False
        if not user_data['share_contact']:
            user_data['phone']    = ''
            user_data['whatsapp'] = ''
            user_data['name']     = user_data['pseudo']

        cache.set(f'{NEARBY_PREFIX}{session_id}', user_data, timeout=NEARBY_TTL)

        # Récupérer les utilisateurs à proximité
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
            from django_redis import get_redis_connection
            redis_conn = get_redis_connection("default")
            raw_keys = redis_conn.keys(f'{NEARBY_PREFIX}*')
            keys = [k.decode() if isinstance(k, bytes) else k for k in raw_keys]
        except Exception:
            keys = []

        nearby = []
        for key in keys:
            try:
                user = django_cache.get(key)
                if not user or user.get('session_id') == my_session_id:
                    continue
                dist = haversine_km(my_lat, my_lng, user['lat'], user['lng'])
                if dist <= radius_km:
                    # Ne transmettre le téléphone que si share_contact = True
                    visible = {
                        'lat':         user['lat'],
                        'lng':         user['lng'],
                        'role':        user['role'],
                        'pseudo':      user['pseudo'],
                        'emoji':       user['emoji'],
                        'color':       user['color'],
                        'session_id':  user['session_id'],
                        'description': user.get('description', ''),
                        'share_contact': user.get('share_contact', True),
                        'distance_km': round(dist, 2),
                    }
                    if user.get('share_contact', True):
                        visible['name']     = user.get('name', '')
                        visible['phone']    = user.get('phone', '')
                        visible['whatsapp'] = user.get('whatsapp', '')

                    nearby.append(visible)
            except Exception:
                continue

        nearby.sort(key=lambda u: u.get('distance_km', 999))
        return nearby[:50]
