"""
Consumers WebSocket - Ghost.io
Gère la communication temps réel via Django Channels
"""

import json
import logging
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger('chat')


class ChatConsumer(AsyncWebsocketConsumer):
    """
    Consumer WebSocket principal.
    Gère les connexions aux salons, l'envoi de messages,
    les réactions et les indicateurs de présence.
    """

    async def connect(self):
        """Connexion au salon via WebSocket."""
        self.room_slug = self.scope['url_route']['kwargs']['room_slug']
        self.room_group_name = f'chat_{self.room_slug}'
        self.session_id = self.scope.get('session_id', 'anonymous')

        # Vérifier que le salon existe
        room = await self.get_room(self.room_slug)
        if not room:
            await self.close(code=4004)
            return

        self.room = room

        # Rejoindre le groupe du salon
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )

        await self.accept()

        # Incrémenter le compteur de présence
        await self.update_presence(delta=1)

        # Envoyer l'historique récent des messages
        messages = await self.get_recent_messages()
        await self.send(text_data=json.dumps({
            'type': 'history',
            'messages': messages,
            'online_count': await self.get_online_count(),
        }))

        # Notifier les autres du nouvel arrivant
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'presence_update',
                'online_count': await self.get_online_count(),
            }
        )

        logger.info(f'WebSocket connected: {self.session_id[:8]} -> #{self.room_slug}')

    async def disconnect(self, close_code):
        """Déconnexion du salon."""
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

        # Décrémenter le compteur de présence
        await self.update_presence(delta=-1)

        # Notifier les autres
        try:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'presence_update',
                    'online_count': await self.get_online_count(),
                }
            )
        except Exception:
            pass

        logger.info(f'WebSocket disconnected: {self.session_id[:8]} from #{self.room_slug}')

    async def receive(self, text_data):
        """Réception d'un message depuis le client."""
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        msg_type = data.get('type')

        handlers = {
            'message': self.handle_chat_message,
            'reaction': self.handle_reaction,
            'report': self.handle_report,
            'typing': self.handle_typing,
            'media': self.handle_media,
        }

        handler = handlers.get(msg_type)
        if handler:
            await handler(data)

    # ─── Handlers entrants ───────────────────────────────────────────────────

    async def handle_chat_message(self, data):
        """Traitement et diffusion d'un message texte."""
        text = data.get('text', '').strip()
        if not text or len(text) > 2000:
            return

        pseudo = data.get('pseudo', 'Anonyme')
        emoji = data.get('emoji', '👤')
        color = data.get('color', '#888888')

        # Anti-spam : vérification rate limit
        if not await self.check_rate_limit():
            await self.send(text_data=json.dumps({
                'type': 'error',
                'code': 'rate_limited',
                'message': 'Trop de messages. Ralentissez.',
            }))
            return

        # Filtre de mots bannis (middleware côté DB)
        filtered_text = await self.filter_text(text)

        # Sauvegarde en base
        message = await self.save_message(pseudo, emoji, color, filtered_text)

        # Diffusion à tout le groupe
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'chat_message',
                'message': message,
            }
        )

    async def handle_reaction(self, data):
        """Ajout/mise à jour d'une réaction emoji."""
        message_id = data.get('message_id')
        emoji = data.get('emoji', '🔥')

        if not message_id:
            return

        updated = await self.add_reaction(message_id, emoji)
        if updated:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'reaction_update',
                    'message_id': str(message_id),
                    'emoji': emoji,
                    'count': updated,
                }
            )

    async def handle_report(self, data):
        """Signalement d'un message."""
        message_id = data.get('message_id')
        reason = data.get('reason', '')

        if not message_id:
            return

        result = await self.report_message(message_id, reason)
        if result:
            # Si le seuil est atteint, notifier la modération
            if result.get('moderated'):
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'message_moderated',
                        'message_id': str(message_id),
                    }
                )

    async def handle_typing(self, data):
        """Indicateur de frappe en cours."""
        pseudo = data.get('pseudo', 'Quelqu\'un')
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'typing_indicator',
                'pseudo': pseudo,
                'session_id': self.session_id,
            }
        )

    async def handle_media(self, data):
        """Notification d'upload de média (l'upload se fait via REST)."""
        media_id = data.get('media_id')
        message_id = data.get('message_id')
        if media_id:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'media_shared',
                    'media_id': str(media_id),
                    'message_id': str(message_id) if message_id else None,
                }
            )

    # ─── Handlers sortants (group_send → WebSocket) ──────────────────────────

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            'type': 'message',
            'message': event['message'],
        }))

    async def presence_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'presence',
            'online_count': event['online_count'],
        }))

    async def reaction_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'reaction',
            'message_id': event['message_id'],
            'emoji': event['emoji'],
            'count': event['count'],
        }))

    async def message_moderated(self, event):
        await self.send(text_data=json.dumps({
            'type': 'moderated',
            'message_id': event['message_id'],
        }))

    async def typing_indicator(self, event):
        # Ne pas renvoyer au même utilisateur
        if event.get('session_id') != self.session_id:
            await self.send(text_data=json.dumps({
                'type': 'typing',
                'pseudo': event['pseudo'],
            }))

    async def media_shared(self, event):
        await self.send(text_data=json.dumps({
            'type': 'media',
            'media_id': event['media_id'],
            'message_id': event.get('message_id'),
        }))

    # ─── Helpers DB (sync_to_async) ──────────────────────────────────────────

    @database_sync_to_async
    def get_room(self, slug):
        from core_apps.chat.models import Room
        try:
            return Room.objects.get(slug=slug, is_active=True)
        except Room.DoesNotExist:
            return None

    @database_sync_to_async
    def get_recent_messages(self):
        from core_apps.chat.models import Message
        from django.utils import timezone
        messages = (
            Message.objects
            .filter(room=self.room, is_deleted=False, expires_at__gt=timezone.now())
            .select_related()
            .prefetch_related('reactions', 'media')
            .order_by('-created_at')[:50]
        )
        return [m.to_dict() for m in reversed(list(messages))]

    @database_sync_to_async
    def save_message(self, pseudo, emoji, color, text):
        from core_apps.chat.models import Message
        msg = Message.objects.create(
            room=self.room,
            session_id=self.session_id,
            pseudo=pseudo,
            emoji=emoji,
            color=color,
            text=text,
        )
        return msg.to_dict()

    @database_sync_to_async
    def add_reaction(self, message_id, emoji):
        from core_apps.chat.models import Message, Reaction
        try:
            message = Message.objects.get(id=message_id, room=self.room)
            reaction, _ = Reaction.objects.get_or_create(message=message, emoji=emoji)
            reaction.count += 1
            reaction.save(update_fields=['count'])
            return reaction.count
        except Message.DoesNotExist:
            return None

    @database_sync_to_async
    def report_message(self, message_id, reason):
        from core_apps.chat.models import Message, Report
        try:
            message = Message.objects.get(id=message_id, room=self.room)
            Report.objects.get_or_create(
                message=message,
                session_id=self.session_id,
                defaults={'reason': reason}
            )
            return {'moderated': message.is_moderated}
        except (Message.DoesNotExist, Exception):
            return None

    @database_sync_to_async
    def filter_text(self, text):
        """Applique le filtre de mots bannis."""
        import re
        banned = settings.GHOSTIO.get('BANNED_WORDS', [])
        if not banned:
            return text
        pattern = re.compile('|'.join(re.escape(w) for w in banned), re.IGNORECASE)
        return pattern.sub(lambda m: '*' * len(m.group()), text)

    # ─── Cache / Présence ────────────────────────────────────────────────────

    async def update_presence(self, delta):
        """Mise à jour du compteur de présence Redis."""
        key = f'room:{self.room_slug}:online'
        current = cache.get(key, 0)
        new_count = max(0, current + delta)
        cache.set(key, new_count, timeout=3600)

    async def get_online_count(self):
        key = f'room:{self.room_slug}:online'
        return cache.get(key, 0)

    async def check_rate_limit(self):
        """Rate limiting : max N messages/minute par session."""
        limit = settings.GHOSTIO.get('RATE_LIMIT_PER_MINUTE', 20)
        key = f'ratelimit:{self.session_id}:{self.room_slug}'
        count = cache.get(key, 0)
        if count >= limit:
            return False
        cache.set(key, count + 1, timeout=60)
        return True
