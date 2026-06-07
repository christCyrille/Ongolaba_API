"""
NearbyConsumer — gère les utilisateurs avec ET sans géolocalisation.
- Avec position GPS → filtre par rayon + tri par distance
- Sans position GPS → retourne tous les utilisateurs actifs, sans distance
"""

import json
import math
import logging
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.core.cache import cache
from django.conf import settings

logger = logging.getLogger('chat')

NEARBY_TTL      = 120
NEARBY_PREFIX   = 'nearby_v2:'
ACTIVE_SESSIONS = 'nearby_active_sessions'


def haversine_km(lat1, lng1, lat2, lng2):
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
        logger.info(f'[Nearby] Disconnected: {self.session_id[:8]}')

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return
        if data.get('type') == 'update_position':
            await self.handle_update_position(data)

    async def handle_update_position(self, data):
        session_id     = data.get('session_id') or self.session_id
        share_position = data.get('share_position', True)
        no_position    = data.get('no_position', False)

        # ── Extraire les coordonnées ──────────────────────────────────────────
        lat = None
        lng = None
        if not no_position:
            try:
                lat = float(data['lat']) if data.get('lat') is not None else None
                lng = float(data['lng']) if data.get('lng') is not None else None
            except (ValueError, TypeError):
                lat = lng = None

        has_position = lat is not None and lng is not None

        # ── Partage de position désactivé → retirer du cache ─────────────────
        if not share_position:
            await self._remove_from_active(session_id)
            cache.delete(f'{NEARBY_PREFIX}{session_id}')
            await self.send(text_data=json.dumps({
                'type': 'nearby_users', 'users': [], 'total': 0,
                'no_position': True,
            }))
            return

        # ── Récupérer is_verified + profile_photo_url depuis la BDD ──────────
        # Mis en cache 60 s pour éviter une requête DB toutes les 3 s.
        # Invalidé immédiatement après upload photo ou approbation admin.
        driver_cache_key = f'driver_profile_v1:{session_id}'
        driver_info = cache.get(driver_cache_key)
        if driver_info is None:
            driver_info = await self._get_driver_profile(session_id)
            cache.set(driver_cache_key, driver_info, timeout=60)
            logger.info(
                f'[Nearby] driver_info loaded from DB for {session_id[:8]}: '
                f'verified={driver_info.get("is_verified")} '
                f'photo={"yes" if driver_info.get("profile_photo_url") else "no"}'
            )

        # ── Construire le profil ──────────────────────────────────────────────
        share_contact = bool(data.get('share_contact', True))

        user_data = {
            'lat':               lat,
            'lng':               lng,
            'accuracy':          float(data.get('accuracy') or 0) if has_position else None,
            'has_position':      has_position,
            'role':              str(data.get('role')        or 'passenger')[:20],
            'pseudo':            str(data.get('pseudo')      or 'Anonyme')[:50],
            'emoji':             str(data.get('emoji')       or '👤')[:10],
            'color':             str(data.get('color')       or '#888888')[:10],
            'session_id':        str(session_id)[:64],
            'description':       str(data.get('description') or '')[:150],
            'share_contact':     share_contact,
            'name':              str(data.get('name')        or '')[:60] if share_contact else '',
            'phone':             str(data.get('phone')       or '')[:20] if share_contact else '',
            'whatsapp':          str(data.get('whatsapp')    or '')[:20] if share_contact else '',
            # ── Vérification & photo (issus de DriverProfile en BDD) ──────────
            'is_verified':       driver_info.get('is_verified', False),
            'profile_photo_url': driver_info.get('profile_photo_url'),
        }

        # ── Stocker en cache ──────────────────────────────────────────────────
        cache.set(f'{NEARBY_PREFIX}{session_id}', user_data, timeout=NEARBY_TTL)
        await self._add_to_active(session_id)

        logger.info(
            f'[Nearby] Stored {session_id[:8]} ({user_data["role"]}) '
            f'pos={has_position} verified={user_data["is_verified"]} '
            f'photo={"yes" if user_data["profile_photo_url"] else "no"}'
        )

        # ── Récupérer les utilisateurs à proximité ────────────────────────────
        radius_km = float(data.get('radius_km', 15))
        nearby = await self._get_nearby_users(lat, lng, radius_km, session_id, has_position)

        logger.info(f'[Nearby] Returning {len(nearby)} users to {session_id[:8]}')

        await self.send(text_data=json.dumps({
            'type':        'nearby_users',
            'users':       nearby,
            'total':       len(nearby),
            'no_position': not has_position,
        }))

    @database_sync_to_async
    def _add_to_active(self, session_id):
        sessions = cache.get(ACTIVE_SESSIONS) or set()
        sessions.add(session_id)
        cache.set(ACTIVE_SESSIONS, sessions, timeout=NEARBY_TTL + 30)

    @database_sync_to_async
    def _remove_from_active(self, session_id):
        sessions = cache.get(ACTIVE_SESSIONS) or set()
        sessions.discard(session_id)
        cache.set(ACTIVE_SESSIONS, sessions, timeout=NEARBY_TTL + 30)

    @database_sync_to_async
    def _get_driver_profile(self, session_id):
        """
        Lit DriverProfile en base et retourne is_verified + URL absolue de la photo.

        L'URL est construite sans `request` (contexte WebSocket) :
          settings.BASE_URL  (ex: "https://api.ongolaba.com")
          + settings.MEDIA_URL (ex: "/mediafiles/")
          + profile.profile_photo.name (ex: "drivers/photos/2025/06/photo.jpg")

        → "https://api.ongolaba.com/mediafiles/drivers/photos/2025/06/photo.jpg"

        Retourne toujours un dict — jamais None.
        """
        logger.info(
                session_id
            )
        
        logger.info(
                DriverProfile.objects.filter(session_id=session_id).first()
            )
        try:
            from core_apps.chat.models import DriverProfile

            profile = DriverProfile.objects.filter(session_id=session_id).first()
            logger.info(
                profile
            )
            logger.info(
                profile.profile_photo
            )
            logger.info(
                profile.profile_photo.name
            )
            if not profile:
                logger.debug(f'[Nearby] No DriverProfile for {session_id[:8]}')
                return {'is_verified': False, 'profile_photo_url': None}
            

            # Construire l'URL absolue sans request
            photo_url = None
            if profile.profile_photo and profile.profile_photo.name:
                base  = getattr(settings, 'BASE_URL', '').rstrip('/')
                media = settings.MEDIA_URL.rstrip('/')
                name  = profile.profile_photo.name.lstrip('/')
                photo_url = f"{base}{media}/{name}"

            logger.info(
                f'[Nearby] DriverProfile found for {session_id[:8]}: '
                f'status={profile.verification_status} photo_url={photo_url}'
            )

            return {
                'is_verified':       profile.is_verified,
                'profile_photo_url': photo_url,
            }

        except Exception as e:
            logger.error(
                f'[Nearby] _get_driver_profile FAILED for {session_id[:8]}: '
                f'{type(e).__name__}: {e}'
            )
            return {'is_verified': False, 'profile_photo_url': None}

    @database_sync_to_async
    def _get_nearby_users(self, my_lat, my_lng, radius_km, my_session_id, has_position):
        """
        - Si has_position=True  → filtre par rayon + distance calculée
        - Si has_position=False → retourne TOUS les utilisateurs actifs (sans distance)
        """
        active_sessions = cache.get(ACTIVE_SESSIONS) or set()

        logger.info(
            f'[Nearby] Active sessions: {len(active_sessions)} | '
            f'has_position={has_position}'
        )

        nearby    = []
        stale_ids = set()

        for sid in list(active_sessions):
            if sid == my_session_id:
                continue

            user = cache.get(f'{NEARBY_PREFIX}{sid}')
            if not user:
                stale_ids.add(sid)
                continue

            # ── Construire l'objet visible ────────────────────────────────────
            visible = {
                'role':              user.get('role', 'passenger'),
                'pseudo':            user.get('pseudo', 'Anonyme'),
                'emoji':             user.get('emoji', '👤'),
                'color':             user.get('color', '#888888'),
                'session_id':        user.get('session_id', sid),
                'description':       user.get('description', ''),
                'share_contact':     user.get('share_contact', True),
                'has_position':      user.get('has_position', False),
                'lat':               user.get('lat'),
                'lng':               user.get('lng'),
                # ── Propagés depuis user_data stocké en cache ─────────────────
                'is_verified':       user.get('is_verified', False),
                'profile_photo_url': user.get('profile_photo_url'),
            }

            if user.get('share_contact', True):
                visible['name']     = user.get('name', '')
                visible['phone']    = user.get('phone', '')
                visible['whatsapp'] = user.get('whatsapp', '')

            # ── Calcul de distance si les deux ont une position ───────────────
            if has_position and user.get('has_position') and user.get('lat') and user.get('lng'):
                try:
                    dist = haversine_km(my_lat, my_lng, float(user['lat']), float(user['lng']))
                    if dist > radius_km:
                        continue
                    visible['distance_km'] = round(dist, 2)
                except (ValueError, TypeError):
                    visible['distance_km'] = None
            else:
                visible['distance_km'] = None

            nearby.append(visible)

        # Nettoyer sessions expirées
        if stale_ids:
            active_sessions -= stale_ids
            cache.set(ACTIVE_SESSIONS, active_sessions, timeout=NEARBY_TTL + 30)

        # Tri : avec distance d'abord, puis sans position
        nearby.sort(key=lambda u: (
            u.get('distance_km') is None,
            u.get('distance_km') or 9999,
        ))

        return nearby[:50]