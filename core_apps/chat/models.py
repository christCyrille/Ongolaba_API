"""
Models Ghost.io
- Room : Salons thématiques
- Message : Messages éphémères avec TTL
- Media : Fichiers uploadés éphémères
- Report : Système de signalement
- Reaction : Réactions aux messages
"""

import uuid
from django.db import models
from django.utils import timezone
from django.conf import settings
from datetime import timedelta


def get_message_expiry():
    """Retourne la date d'expiration d'un message (TTL configurable)."""
    ttl = settings.GHOSTIO.get('MESSAGE_TTL_HOURS', 24)
    return timezone.now() + timedelta(hours=ttl)


def get_media_expiry():
    """Retourne la date d'expiration d'un média."""
    ttl = settings.GHOSTIO.get('MEDIA_TTL_HOURS', 24)
    return timezone.now() + timedelta(hours=ttl)


def media_upload_path(instance, filename):
    """Génère un chemin de stockage sécurisé pour les médias."""
    ext = filename.rsplit('.', 1)[-1].lower()
    return f'ephemeral/{uuid.uuid4().hex}.{ext}'


class Room(models.Model):
    """Salon de discussion thématique."""

    slug = models.SlugField(unique=True, max_length=50)
    name = models.CharField(max_length=100)
    description = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Salon'
        verbose_name_plural = 'Salons'

    def __str__(self):
        return f'#{self.name}'

    @property
    def online_count(self):
        """Nombre d'utilisateurs actifs (basé sur le cache Redis)."""
        from django.core.cache import cache
        return cache.get(f'room:{self.slug}:online', 0)

    @property
    def message_count(self):
        return self.messages.filter(is_deleted=False).count()


class Message(models.Model):
    """Message éphémère avec suppression automatique après TTL."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='messages')

    # Identité anonyme (pas de FK vers User)
    session_id = models.CharField(max_length=64, db_index=True)
    pseudo = models.CharField(max_length=50)
    emoji = models.CharField(max_length=10, default='👤')
    color = models.CharField(max_length=7, default='#888888')

    # Contenu
    text = models.TextField(max_length=2000)
    is_deleted = models.BooleanField(default=False)
    is_moderated = models.BooleanField(default=False)

    # Temporalité
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    expires_at = models.DateTimeField(default=get_message_expiry, db_index=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'Message'
        verbose_name_plural = 'Messages'
        indexes = [
            models.Index(fields=['room', 'created_at']),
            models.Index(fields=['expires_at']),
            models.Index(fields=['session_id']),
        ]

    def __str__(self):
        return f'{self.pseudo} @ {self.room.name}: {self.text[:50]}'

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    @property
    def report_count(self):
        return self.reports.filter(is_valid=True).count()

    def soft_delete(self):
        """Suppression logique du message."""
        self.is_deleted = True
        self.save(update_fields=['is_deleted'])

    def moderate(self):
        """Masquage par la modération automatique."""
        self.is_moderated = True
        self.save(update_fields=['is_moderated'])

    def to_dict(self):
        threshold = settings.GHOSTIO.get('REPORT_THRESHOLD', 3)
        is_hidden = self.is_moderated or (self.report_count >= threshold)
        return {
            'id': str(self.id),
            'session_id': self.session_id,
            'pseudo': self.pseudo,
            'emoji': self.emoji,
            'color': self.color,
            'text': '[Masqué par la modération]' if is_hidden else self.text,
            'is_moderated': is_hidden,
            'created_at': self.created_at.isoformat(),
            'expires_at': self.expires_at.isoformat(),
            'reactions': {r.emoji: r.count for r in self.reactions.all()},
            # ✅ Utiliser une URL relative — le front ajoutera le domaine si besoin
            'media': [
                {
                    'id': str(m.id),
                    'url': m.file.url if m.file else None,  # URL relative /mediafiles/...
                    'mime_type': m.mime_type,
                }
                for m in self.media.filter(is_deleted=False)
            ],
        }

class Media(models.Model):
    """Fichier média éphémère lié à un message."""

    ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(
        Message, on_delete=models.CASCADE, related_name='media', null=True, blank=True
    )
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='media')
    session_id = models.CharField(max_length=64)

    file = models.ImageField(upload_to=media_upload_path)
    mime_type = models.CharField(max_length=50)
    file_size = models.PositiveIntegerField()

    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=get_media_expiry)

    class Meta:
        verbose_name = 'Média'
        verbose_name_plural = 'Médias'

    def __str__(self):
        return f'Media {self.id} ({self.mime_type})'

    def to_dict(self):
        return {
            'id': str(self.id),
            'url': self.file.url if self.file else None,
            'mime_type': self.mime_type,
        }


class Reaction(models.Model):
    """Réactions emoji sur un message (compteur agrégé)."""

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='reactions')
    emoji = models.CharField(max_length=10)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = ('message', 'emoji')
        verbose_name = 'Réaction'
        verbose_name_plural = 'Réactions'

    def __str__(self):
        return f'{self.emoji} x{self.count} on {self.message_id}'


class Report(models.Model):
    """Signalement d'un message par un utilisateur anonyme."""

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='reports')
    session_id = models.CharField(max_length=64)
    reason = models.CharField(max_length=200, blank=True)
    is_valid = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Un utilisateur ne peut signaler qu'une fois par message
        unique_together = ('message', 'session_id')
        verbose_name = 'Signalement'
        verbose_name_plural = 'Signalements'

    def __str__(self):
        return f'Report on {self.message_id} by {self.session_id[:8]}'

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        # Vérifier si le seuil de modération est atteint
        threshold = settings.GHOSTIO.get('REPORT_THRESHOLD', 3)
        if self.message.report_count >= threshold:
            self.message.moderate()
