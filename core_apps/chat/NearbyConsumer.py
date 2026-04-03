"""
NearbyConsumer — WebSocket géolocalisation + contacts
Utilise un Set Redis pour tracker les sessions actives.
Pas de scan Redis — compatible avec tous les backends cache Django.
"""

import json
import math
import logging
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.core.cache import cache

logger = logging.getLogger('chat')

NEARBY_TTL      = 120           # Secondes avant expiration (utilisateur inactif)
NEARBY_PREFIX   = 'nearby_v2:'  # Clé de chaque utilisateur
ACTIVE_SESSIONS = 'nearby_active_sessions'  # Set des sessions actives


def haversine_km(lat1, lng1, lat2, lng2):
    """Distance en km entre deux coordonnées GPS (formule de Haversine)."""
    R = 6371
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (math.sin(d_lat / 2) ** 2
         + math.cos(math.radians(lat1))
         * math.cos(math.radians(lat2))
         * math.sin(d_lng / 2) ** 2)
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class NearbyConsumer(AsyncWebsocketConsumer):

    async def connect(self):
        self.session_id = self.scope.get('session_id', 'anonymous')
        await self.accept()
        logger.info(f'[Nearby] Connected: {self.session_id[:8]}')

    async def disconnect(self, close_code):
        await self._remove_from_active(self.session_id)
        cache.delete(f'{NEARBY_PREFIX}{self.session_id}')
        logger.info(f'[Nearby] Disconnected + removed: {self.session_id[:8]}')

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        if data.get('type') == 'update_position':
            await self.handle_update_position(data)

    async def handle_update_position(self, data):
        try:
            lat = float(data['lat'])
            lng = float(data['lng'])
        except (KeyError, ValueError, TypeError):
            logger.warning(f'[Nearby] Invalid position data from {self.session_id[:8]}')
            return

        share_position = data.get('share_position', True)

        if not share_position:
            # Utilisateur a désactivé le partage → le retirer
            await self._remove_from_active(self.session_id)
            cache.delete(f'{NEARBY_PREFIX}{self.session_id}')
            await self.send(text_data=json.dumps({
                'type': 'nearby_users', 'users': [], 'total': 0
            }))
            return

        session_id = data.get('session_id') or self.session_id
        radius_km  = float(data.get('radius_km', 15))

        # ── Construire le profil complet ──────────────────────────────────────
        share_contact = bool(data.get('share_contact', True))
        user_data = {
            'lat':           lat,
            'lng':           lng,
            'accuracy':      float(data.get('accuracy') or 100),
            'role':          str(data.get('role') or 'passenger')[:20],
            'pseudo':        str(data.get('pseudo') or 'Anonyme')[:50],
            'emoji':         str(data.get('emoji') or '👤')[:10],
            'color':         str(data.get('color') or '#888888')[:10],
            'session_id':    str(session_id)[:64],
            'description':   str(data.get('description') or '')[:150],
            'share_contact': share_contact,
            # Contact — stocké uniquement si partagé
            'name':          str(data.get('name') or '')[:60]     if share_contact else '',
            'phone':         str(data.get('phone') or '')[:20]    if share_contact else '',
            'whatsapp':      str(data.get('whatsapp') or '')[:20] if share_contact else '',
        }

        # ── Stocker en cache ──────────────────────────────────────────────────
        cache.set(f'{NEARBY_PREFIX}{session_id}', user_data, timeout=NEARBY_TTL)

        # ── Ajouter à la liste des sessions actives ───────────────────────────
        await self._add_to_active(session_id)

        logger.info(
            f'[Nearby] Position stored for {session_id[:8]} '
            f'({user_data["role"]}) at ({lat:.4f}, {lng:.4f})'
        )

        # ── Récupérer les utilisateurs à proximité ────────────────────────────
        nearby = await self._get_nearby_users(lat, lng, radius_km, session_id)

        logger.info(f'[Nearby] Found {len(nearby)} users near {session_id[:8]}')

        await self.send(text_data=json.dumps({
            'type':  'nearby_users',
            'users': nearby,
            'total': len(nearby),
        }))

    # ─── Helpers cache (sync_to_async) ───────────────────────────────────────

    @database_sync_to_async
    def _add_to_active(self, session_id):
        """Ajoute la session au Set des sessions actives."""
        sessions = cache.get(ACTIVE_SESSIONS) or set()
        sessions.add(session_id)
        # TTL légèrement plus long que les positions individuelles
        cache.set(ACTIVE_SESSIONS, sessions, timeout=NEARBY_TTL + 30)

    @database_sync_to_async
    def _remove_from_active(self, session_id):
        """Retire la session du Set."""
        sessions = cache.get(ACTIVE_SESSIONS) or set()
        sessions.discard(session_id)
        cache.set(ACTIVE_SESSIONS, sessions, timeout=NEARBY_TTL + 30)

    @database_sync_to_async
    def _get_nearby_users(self, my_lat, my_lng, radius_km, my_session_id):
        """
        Récupère tous les utilisateurs dans le rayon spécifié.
        Utilise le Set ACTIVE_SESSIONS pour éviter le scan Redis.
        """
        # Récupérer la liste des sessions actives
        active_sessions = cache.get(ACTIVE_SESSIONS) or set()

        logger.info(
            f'[Nearby] Active sessions: {len(active_sessions)} | '
            f'Searching within {radius_km} km of ({my_lat:.4f}, {my_lng:.4f})'
        )

        nearby     = []
        stale_ids  = set()  # Sessions dont les données ont expiré

        for sid in list(active_sessions):
            if sid == my_session_id:
                continue

            user = cache.get(f'{NEARBY_PREFIX}{sid}')
            if not user:
                # Position expirée → marquer pour nettoyage
                stale_ids.add(sid)
                continue

            try:
                dist = haversine_km(my_lat, my_lng, float(user['lat']), float(user['lng']))
            except (KeyError, ValueError):
                stale_ids.add(sid)
                continue

            if dist <= radius_km:
                visible = {
                    'lat':           user['lat'],
                    'lng':           user['lng'],
                    'role':          user.get('role', 'passenger'),
                    'pseudo':        user.get('pseudo', 'Anonyme'),
                    'emoji':         user.get('emoji', '👤'),
                    'color':         user.get('color', '#888888'),
                    'session_id':    user.get('session_id', sid),
                    'description':   user.get('description', ''),
                    'share_contact': user.get('share_contact', True),
                    'distance_km':   round(dist, 2),
                }
                # N'inclure les coordonnées de contact que si autorisé
                if user.get('share_contact', True):
                    visible['name']     = user.get('name', '')
                    visible['phone']    = user.get('phone', '')
                    visible['whatsapp'] = user.get('whatsapp', '')

                nearby.append(visible)

        # Nettoyer les sessions expirées du Set
        if stale_ids:
            active_sessions -= stale_ids
            cache.set(ACTIVE_SESSIONS, active_sessions, timeout=NEARBY_TTL + 30)
            logger.info(f'[Nearby] Cleaned {len(stale_ids)} stale sessions')

        nearby.sort(key=lambda u: u.get('distance_km', 999))
        return nearby[:50]
