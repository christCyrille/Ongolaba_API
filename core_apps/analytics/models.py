"""
Models Analytics — meettos.com
Adapté pour la plateforme de mobilité anonyme :
- Sessions chat, rôles (driver/passenger), carte de proximité, contacts
"""

from django.db import models
from django.utils import timezone


class PageView(models.Model):
    """Chaque visite de page / ouverture de la PWA."""
    session_id = models.CharField(max_length=64, blank=True, db_index=True)
    path       = models.CharField(max_length=300)
    referrer   = models.CharField(max_length=500, blank=True)
    role       = models.CharField(max_length=20, blank=True,
                                  choices=[('driver','Chauffeur'),('passenger','Passager'),('unknown','Inconnu')])
    device     = models.CharField(max_length=20, blank=True,
                                  choices=[('desktop','Desktop'),('mobile','Mobile'),('tablet','Tablet')])
    browser    = models.CharField(max_length=50, blank=True)
    duration_s = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'analytics_pageviews'
        indexes  = [
            models.Index(fields=['created_at']),
            models.Index(fields=['role', 'created_at']),
            models.Index(fields=['session_id']),
        ]


class Event(models.Model):
    """Événements clés sur la plateforme meettos.com."""
    TYPES = [
        # Onboarding & identité
        ('onboarding_complete',  'Onboarding terminé'),
        ('role_driver',          'Rôle choisi : Chauffeur'),
        ('role_passenger',       'Rôle choisi : Passager'),
        ('identity_regenerated', 'Identité régénérée'),
        ('role_changed',         'Rôle changé'),
        # Chat
        ('message_sent',         'Message envoyé'),
        ('media_uploaded',       'Média uploadé'),
        ('reaction_added',       'Réaction ajoutée'),
        ('message_reported',     'Message signalé'),
        ('room_joined',          'Salon rejoint'),
        ('reply_sent',           'Réponse envoyée'),
        # Carte / Proximité
        ('map_opened',           'Carte ouverte'),
        ('geo_granted',          'GPS autorisé'),
        ('geo_denied',           'GPS refusé'),
        ('geo_skipped',          'GPS ignoré'),
        ('profile_completed',    'Profil contact complété'),
        ('contact_viewed',       'Fiche contact vue'),
        ('call_initiated',       'Appel téléphonique lancé'),
        ('whatsapp_initiated',   'WhatsApp lancé'),
        ('sms_initiated',        'SMS lancé'),
        ('route_opened',         'Itinéraire ouvert'),
        # Session
        ('session_start',        'Session démarrée'),
        ('theme_changed',        'Thème changé'),
        ('language_changed',     'Langue changée'),
        ('contact_form_sent',    'Formulaire contact envoyé'),
    ]

    session_id  = models.CharField(max_length=64, blank=True, db_index=True)
    role        = models.CharField(max_length=20, blank=True)  # driver | passenger
    event_type  = models.CharField(max_length=30, choices=TYPES, db_index=True)
    label       = models.CharField(max_length=200, blank=True)
    value       = models.FloatField(null=True, blank=True)
    metadata    = models.JSONField(default=dict, blank=True)
    created_at  = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'analytics_events'
        indexes  = [
            models.Index(fields=['event_type', 'created_at']),
            models.Index(fields=['role', 'created_at']),
        ]


class RoomActivity(models.Model):
    """Activité par salon de chat."""
    room_slug  = models.CharField(max_length=50, db_index=True)
    session_id = models.CharField(max_length=64, blank=True)
    role       = models.CharField(max_length=20, blank=True)
    messages   = models.PositiveIntegerField(default=0)
    duration_s = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'analytics_room_activity'
        indexes  = [models.Index(fields=['room_slug', 'created_at'])]


class MapSession(models.Model):
    """Session d'utilisation de la carte de proximité."""
    session_id   = models.CharField(max_length=64, db_index=True)
    role         = models.CharField(max_length=20, blank=True)
    had_gps      = models.BooleanField(default=False)
    nearby_count = models.PositiveIntegerField(default=0)  # utilisateurs vus
    contacts_viewed = models.PositiveIntegerField(default=0)
    actions_taken   = models.PositiveIntegerField(default=0)  # appels + WA + SMS + itinéraire
    created_at   = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = 'analytics_map_sessions'
        indexes  = [models.Index(fields=['created_at'])]