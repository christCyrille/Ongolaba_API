"""
Models Ghost.io — ajout reply_to sur Message
"""

import uuid
from django.db import models
from django.utils import timezone
from django.conf import settings
from datetime import timedelta
# À ajouter dans core_apps/chat/models.py (ou votre app principale)

def get_message_expiry():
    ttl = settings.GHOSTIO.get('MESSAGE_TTL_HOURS', 24)
    return timezone.now() + timedelta(hours=ttl)


def get_media_expiry():
    ttl = settings.GHOSTIO.get('MEDIA_TTL_HOURS', 24)
    return timezone.now() + timedelta(hours=ttl)


def media_upload_path(instance, filename):
    ext = filename.rsplit('.', 1)[-1].lower()
    folder = 'videos' if instance.is_video else 'images'
    return f'ephemeral/{folder}/{uuid.uuid4().hex}.{ext}'


class Room(models.Model):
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
        from django.core.cache import cache
        return cache.get(f'room:{self.slug}:online', 0)

    @property
    def message_count(self):
        return self.messages.filter(is_deleted=False).count()


class Message(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='messages')

    session_id = models.CharField(max_length=64, db_index=True)
    pseudo = models.CharField(max_length=50)
    emoji = models.CharField(max_length=10, default='👤')
    color = models.CharField(max_length=7, default='#888888')

    text = models.TextField(max_length=2000)
    is_deleted = models.BooleanField(default=False)
    is_moderated = models.BooleanField(default=False)

    # ✅ Réponse à un message parent (optionnel)
    reply_to = models.ForeignKey(
        'self',
        null=True, blank=True,
        on_delete=models.SET_NULL,  # Si le parent est supprimé, reply_to = null
        related_name='replies',
        db_index=True,
    )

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
        self.is_deleted = True
        self.save(update_fields=['is_deleted'])

    def moderate(self):
        self.is_moderated = True
        self.save(update_fields=['is_moderated'])

    def to_dict(self):
        threshold = settings.GHOSTIO.get('REPORT_THRESHOLD', 3)
        is_hidden = self.is_moderated or (self.report_count >= threshold)

        # ✅ Inclure un résumé du message parent si reply
        reply_preview = None
        if self.reply_to_id:
            try:
                parent = self.reply_to
                if parent and not parent.is_deleted:
                    parent_hidden = parent.is_moderated
                    reply_preview = {
                        'id':     str(parent.id),
                        'pseudo': parent.pseudo,
                        'emoji':  parent.emoji,
                        'color':  parent.color,
                        'text':   '[Masqué]' if parent_hidden else parent.text[:120],
                    }
            except Exception:
                pass

        return {
            'id':          str(self.id),
            'session_id':  self.session_id,
            'pseudo':      self.pseudo,
            'emoji':       self.emoji,
            'color':       self.color,
            'text':        '[Masqué par la modération]' if is_hidden else self.text,
            'is_moderated': is_hidden,
            'created_at':  self.created_at.isoformat(),
            'expires_at':  self.expires_at.isoformat(),
            'reactions':   {r.emoji: r.count for r in self.reactions.all()},
            'media':       [m.to_dict() for m in self.media.filter(is_deleted=False)],
            'reply_to':    reply_preview,   # ✅ null ou { id, pseudo, emoji, color, text }
        }


class Media(models.Model):
    ALLOWED_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/gif', 'image/webp']
    ALLOWED_VIDEO_TYPES = ['video/mp4', 'video/webm', 'video/ogg', 'video/quicktime']
    ALLOWED_TYPES = ALLOWED_IMAGE_TYPES + ALLOWED_VIDEO_TYPES

    MEDIA_TYPE_IMAGE = 'image'
    MEDIA_TYPE_VIDEO = 'video'
    MEDIA_TYPE_CHOICES = [(MEDIA_TYPE_IMAGE, 'Image'), (MEDIA_TYPE_VIDEO, 'Vidéo')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='media', null=True, blank=True)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name='media')
    session_id = models.CharField(max_length=64)
    file = models.FileField(upload_to=media_upload_path)
    media_type = models.CharField(max_length=10, choices=MEDIA_TYPE_CHOICES, default=MEDIA_TYPE_IMAGE)
    mime_type = models.CharField(max_length=50)
    file_size = models.PositiveIntegerField()
    thumbnail_url = models.URLField(blank=True, null=True)
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(default=get_media_expiry)

    class Meta:
        verbose_name = 'Média'
        verbose_name_plural = 'Médias'

    def __str__(self):
        return f'{self.media_type.upper()} {self.id} ({self.mime_type})'

    @property
    def is_video(self):
        return self.mime_type in self.ALLOWED_VIDEO_TYPES

    @property
    def is_image(self):
        return self.mime_type in self.ALLOWED_IMAGE_TYPES

    def to_dict(self):
        return {
            'id':            str(self.id),
            'url':           self.file.url if self.file else None,
            'mime_type':     self.mime_type,
            'media_type':    self.media_type,
            'thumbnail_url': self.thumbnail_url,
        }


class Reaction(models.Model):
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
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='reports')
    session_id = models.CharField(max_length=64)
    reason = models.CharField(max_length=200, blank=True)
    is_valid = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('message', 'session_id')
        verbose_name = 'Signalement'
        verbose_name_plural = 'Signalements'

    def __str__(self):
        return f'Report on {self.message_id} by {self.session_id[:8]}'

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        threshold = settings.GHOSTIO.get('REPORT_THRESHOLD', 3)
        if self.message.report_count >= threshold:
            self.message.moderate()





class TimeStampedUUIDModel(models.Model):
    pkid = models.BigAutoField(primary_key=True, editable=False)
    id   = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ["-created_at", "-updated_at"]


# ══════════════════════════════════════════════════════════════════════
# FICHIER : core_apps/chat/models.py
# ACTION  : Ajouter ce bloc à la FIN du fichier existant
# ══════════════════════════════════════════════════════════════════════
# ══════════════════════════════════════════════════════════════════════
# FICHIER : core_apps/chat/models.py
# ACTION  : Remplacer l'ancien bloc DriverProfile par celui-ci
#
# CHANGEMENT CLÉ : N'hérite PAS de TimeStampedUUIDModel
# → id = AutoField standard (entier auto-incrémenté)
# → Évite le conflit UUID ↔ BigInt de PostgreSQL
# ══════════════════════════════════════════════════════════════════════

class DriverProfile(TimeStampedUUIDModel):
    """
    Profil chauffeur lié à identity.session_id.
    ⚠️  N'hérite PAS de TimeStampedUUIDModel pour éviter le conflit
        UUID ↔ BigInt lors des migrations PostgreSQL.
    """
    # id = AutoField implicite (entier, pas UUID)

    session_id = models.CharField(
        max_length=128, unique=True, db_index=True,
        verbose_name='Session ID (identity.session_id)',
    )
    profile_photo = models.ImageField(
        upload_to='drivers/photos/%Y/%m/',
        null=True, blank=True,
    )
    id_document_front = models.ImageField(
        upload_to='drivers/id_docs/%Y/%m/',
        null=True, blank=True, verbose_name="Pièce d'identité (recto)",
    )
    id_document_back = models.ImageField(
        upload_to='drivers/id_docs/%Y/%m/',
        null=True, blank=True, verbose_name="Pièce d'identité (verso)",
    )
    id_document_type = models.CharField(
        max_length=30,
        choices=[
            ('national_id',     "Carte nationale d'identité"),
            ('passport',        'Passeport'),
            ('driving_license', 'Permis de conduire'),
            ('residence',       'Titre de séjour'),
        ],
        default='national_id',
    )
    INIT  = 'init'
    PENDING  = 'pending'
    APPROVED = 'approved'
    REJECTED = 'rejected'
    STATUS_CHOICES = [
        (INIT,  'Pas encore'),
        (PENDING,  'En attente'),
        (APPROVED, 'Vérifié ✅'),
        (REJECTED, 'Refusé ❌'),
    ]
    verification_status = models.CharField(
        max_length=20, choices=STATUS_CHOICES,
        default=INIT, db_index=True,
    )
    verified_at      = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default='')
    submitted_at     = models.DateTimeField(null=True, blank=True)
    phone = models.CharField(
        max_length=20,
        blank=True,
        db_index=True,
        help_text="Numéro de téléphone du chauffeur (E.164, ex: +237612345678). "
                  "Utilisé pour la récupération de compte via WhatsApp.",
    )
    class Meta:
        verbose_name        = 'Profil chauffeur'
        verbose_name_plural = 'Profils chauffeurs'
        ordering            = ['-created_at']

    def __str__(self):
        return f"Driver {self.session_id[:14]}… [{self.verification_status}]"

    @property
    def is_verified(self):
        return self.verification_status == self.APPROVED

    @property
    def has_submitted_docs(self):
        return bool(self.id_document_front)
    

# ═══════════════════════════════════════════════════════════════════════════════
# AJOUTS À FAIRE DANS core_apps/chat/models.py
# ═══════════════════════════════════════════════════════════════════════════════
#
# Ce fichier n'est PAS à copier tel quel : il indique les modifications à
# appliquer dans le fichier models.py existant de l'app `chat`.

# ─── 1. AJOUTER ce champ au modèle `DriverProfile` ───────────────────────────
# (place-le à côté des autres champs identitaires)



# ─── 2. AJOUTER ce nouveau modèle EN FIN DE FICHIER ─────────────────────────

class DriverPhoneOTP(models.Model):
    """
    Code OTP envoyé par WhatsApp pour permettre à un chauffeur déjà vérifié
    de récupérer son compte depuis un nouvel appareil.

    Flow :
      1. Sur l'appareil d'origine, le chauffeur a saisi son téléphone
         (DriverProfile.phone) au moment de compléter son profil.
      2. Sur un nouvel appareil, il déclenche la récupération :
         → crée un DriverPhoneOTP avec son nouveau session_id
         → le code est envoyé via WhatsApp à son téléphone
      3. Il saisit le code reçu :
         → si valide et non expiré, on transfère DriverProfile.session_id
           vers le nouveau session_id.
    """
    phone           = models.CharField(max_length=20, db_index=True)
    code_hash       = models.CharField(max_length=128)
    new_session_id  = models.CharField(max_length=64, db_index=True)
    created_at      = models.DateTimeField(auto_now_add=True)
    expires_at      = models.DateTimeField()
    attempts        = models.PositiveSmallIntegerField(default=0)
    used            = models.BooleanField(default=False)
    ip_address      = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['phone', 'used', 'expires_at']),
        ]

    def __str__(self):
        return f"OTP {self.phone} → {self.new_session_id[:8]}... (used={self.used})"

    @property
    def is_expired(self):
        from django.utils import timezone
        return timezone.now() >= self.expires_at

    @property
    def is_valid(self):
        return not self.used and not self.is_expired and self.attempts < 5


# ─── 3. MIGRATION ────────────────────────────────────────────────────────────
# Après avoir ajouté ces modifs, dans le conteneur :
#
#   docker compose -f local.yml exec api python manage.py makemigrations chat
#   docker compose -f local.yml exec api python manage.py migrate
#
# Vérifie que la migration générée contient :
#   - AddField : DriverProfile.phone
#   - CreateModel : DriverPhoneOTP
