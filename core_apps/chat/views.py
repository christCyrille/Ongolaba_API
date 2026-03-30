"""
Serializers & Views REST API - Ghost.io
"""

from rest_framework import serializers, viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.parsers import MultiPartParser, FormParser
from django.conf import settings
from django.utils import timezone
from django.core.cache import cache
import random
import re
import uuid

from .models import Room, Message, Media, Reaction, Report


# ─── Serializers ─────────────────────────────────────────────────────────────

class RoomSerializer(serializers.ModelSerializer):
    online_count = serializers.ReadOnlyField()
    message_count = serializers.ReadOnlyField()

    class Meta:
        model = Room
        fields = ['slug', 'name', 'description', 'online_count', 'message_count']


class ReactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Reaction
        fields = ['emoji', 'count']


class MediaSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = Media
        fields = ['id', 'url', 'mime_type']

    def get_url(self, obj):
        request = self.context.get('request')
        if obj.file and request:
            return request.build_absolute_uri(obj.file.url)
        # ✅ Fallback si pas de request (WebSocket to_dict)
        return obj.file.url if obj.file else None


class MessageSerializer(serializers.ModelSerializer):
    reactions = ReactionSerializer(many=True, read_only=True)
    media = MediaSerializer(many=True, read_only=True)
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            'id', 'pseudo', 'emoji', 'color', 'text',
            'is_moderated', 'created_at', 'expires_at',
            'reactions', 'media', 'is_mine',
        ]

    def get_is_mine(self, obj):
        request = self.context.get('request')
        if request:
            session_id = request.session.get('session_id', '')
            return obj.session_id == session_id
        return False

    def to_representation(self, instance):
        data = super().to_representation(instance)
        threshold = settings.GHOSTIO.get('REPORT_THRESHOLD', 3)
        if instance.is_moderated or instance.report_count >= threshold:
            data['text'] = '[Masqué par la modération]'
            data['is_moderated'] = True
        return data


# ─── Views ───────────────────────────────────────────────────────────────────

class IdentityView(APIView):
    """
    Génère ou récupère l'identité anonyme de la session.
    GET /api/identity/ → retourne le pseudo, emoji, couleur
    POST /api/identity/regenerate/ → génère une nouvelle identité
    """

    ADJECTIVES = [
        'Trading', 'Legal', 'Crypto', 'Silent', 'Dark', 'Neon',
        'Quantum', 'Ghost', 'Cyber', 'Shadow', 'Flux', 'Void',
        'Stealth', 'Blazing', 'Arctic', 'Solar', 'Lunar', 'Iron',
    ]
    NOUNS = [
        'Tiger', 'Eagle', 'Wolf', 'Fox', 'Hawk', 'Lion',
        'Viper', 'Shark', 'Ghost', 'Phantom', 'Cipher', 'Nova',
        'Falcon', 'Raven', 'Cobra', 'Panther', 'Storm', 'Blade',
    ]
    EMOJIS = ['🦊','🐺','🦅','🐯','🦁','🦋','🐉','🦄','🐬','🦜','🐝','🦈']
    COLORS = [
        '#7c6af7', '#f76a8c', '#6af7c4', '#f7c26a',
        '#6aaff7', '#f76af7', '#6af77c', '#f7a06a',
        '#a06af7', '#6af7f7',
    ]

    def _generate_identity(self):
        adj = random.choice(self.ADJECTIVES)
        noun = random.choice(self.NOUNS)
        num = random.randint(10, 99)
        return {
            'pseudo': f'{adj}{noun}_{num}',
            'emoji': random.choice(self.EMOJIS),
            'color': random.choice(self.COLORS),
            'session_id': uuid.uuid4().hex,
        }

    def get(self, request):
        if not request.session.session_key:
            request.session.create()

        identity = request.session.get('identity')
        if not identity:
            identity = self._generate_identity()
            request.session['identity'] = identity
            request.session['session_id'] = identity['session_id']

        return Response(identity)

    def post(self, request):
        """Régénère une nouvelle identité."""
        identity = self._generate_identity()
        request.session['identity'] = identity
        request.session['session_id'] = identity['session_id']
        return Response(identity)


class RoomViewSet(viewsets.ReadOnlyModelViewSet):
    """Liste des salons disponibles."""
    queryset = Room.objects.filter(is_active=True)
    serializer_class = RoomSerializer
    lookup_field = 'slug'

    @action(detail=True, methods=['get'])
    def messages(self, request, slug=None):
        """Historique des messages d'un salon (pagination)."""
        room = self.get_object()
        messages = (
            Message.objects
            .filter(room=room, is_deleted=False, expires_at__gt=timezone.now())
            .prefetch_related('reactions', 'media')
            .order_by('-created_at')[:100]
        )
        serializer = MessageSerializer(
            reversed(list(messages)), many=True, context={'request': request}
        )
        return Response({
            'room': RoomSerializer(room).data,
            'messages': serializer.data,
        })


class MessageViewSet(viewsets.GenericViewSet):
    """Actions sur les messages (réactions, signalements)."""

    serializer_class = MessageSerializer

    def get_session_id(self, request):
        return request.session.get('session_id', request.session.session_key or 'anonymous')

    @action(detail=True, methods=['post'], url_path='react')
    def react(self, request, pk=None):
        """Ajouter une réaction emoji à un message."""
        emoji = request.data.get('emoji', '🔥')
        if len(emoji) > 10:
            return Response({'error': 'Emoji invalide'}, status=400)

        try:
            message = Message.objects.get(id=pk, is_deleted=False)
        except Message.DoesNotExist:
            return Response({'error': 'Message introuvable'}, status=404)

        reaction, _ = Reaction.objects.get_or_create(message=message, emoji=emoji)
        reaction.count += 1
        reaction.save(update_fields=['count'])

        return Response({'emoji': emoji, 'count': reaction.count})

    @action(detail=True, methods=['post'], url_path='report')
    def report(self, request, pk=None):
        """Signaler un message."""
        session_id = self.get_session_id(request)
        reason = request.data.get('reason', '')[:200]

        try:
            message = Message.objects.get(id=pk, is_deleted=False)
        except Message.DoesNotExist:
            return Response({'error': 'Message introuvable'}, status=404)

        _, created = Report.objects.get_or_create(
            message=message,
            session_id=session_id,
            defaults={'reason': reason}
        )

        if not created:
            return Response({'error': 'Déjà signalé'}, status=400)

        return Response({
            'reported': True,
            'moderated': message.is_moderated,
        })


class MediaUploadView(APIView):
    """
    Upload de médias éphémères.
    POST /api/media/upload/ (multipart/form-data)
    Limité à 10 Mo, images uniquement.
    """
    parser_classes = [MultiPartParser, FormParser]

    ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
    MAX_SIZE_BYTES = settings.GHOSTIO.get('MAX_UPLOAD_SIZE_MB', 10) * 1024 * 1024

    def post(self, request):
        file = request.FILES.get('file')
        room_slug = request.data.get('room_slug')
        session_id = request.session.get('session_id', 'anonymous')

        if not file:
            return Response({'error': 'Aucun fichier fourni'}, status=400)

        if file.content_type not in self.ALLOWED_TYPES:
            return Response({'error': 'Type de fichier non autorisé'}, status=400)

        if file.size > self.MAX_SIZE_BYTES:
            return Response({'error': 'Fichier trop volumineux (max 10 Mo)'}, status=400)

        try:
            room = Room.objects.get(slug=room_slug, is_active=True)
        except Room.DoesNotExist:
            return Response({'error': 'Salon introuvable'}, status=404)

        media = Media.objects.create(
            room=room,
            session_id=session_id,
            file=file,
            mime_type=file.content_type,
            file_size=file.size,
        )

        serializer = MediaSerializer(media, context={'request': request})
        return Response(serializer.data, status=201)


class OnlineCountView(APIView):
    """Compteurs de présence par salon."""

    def get(self, request):
        rooms = Room.objects.filter(is_active=True)
        counts = {}
        for room in rooms:
            key = f'room:{room.slug}:online'
            counts[room.slug] = cache.get(key, 0)
        return Response(counts)
