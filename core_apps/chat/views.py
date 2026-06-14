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
import uuid

from .models import Room, Message, Media, Reaction, Report, DriverProfile

# core_apps/chat/views.py  — version corrigée
#
# CHANGEMENT CLÉ : _get_session_id() lit en priorité le header X-Session-Id
# qui contient identity.session_id (même valeur que le WebSocket).
# Le cookie Django sessionid n'est PLUS utilisé pour DriverProfile.

# ─── Utilitaires ─────────────────────────────────────────────────────────────

def _get_client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')




def _get_session_id(request):
    """
    Lit X-Session-Id (= identity.session_id du mobile, même valeur que le WS).
    C'est le seul ID valide pour lier un DriverProfile au NearbyConsumer.
    """
    sid = (
        request.headers.get('X-Session-Id', '')
        or request.data.get('session_id', '')
    ).strip()
    return sid
 
# ═══════════════════════════════════════════════════════════════════════════════
# AJOUTS POUR core_apps/chat/views.py
# ═══════════════════════════════════════════════════════════════════════════════
# Trois nouvelles vues + une mise à jour de DriverProfileView.patch pour
# accepter le téléphone du chauffeur.

import random
from datetime import timedelta
from django.contrib.auth.hashers import make_password, check_password
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import DriverProfile, DriverPhoneOTP
from .whatsapp import send_whatsapp_otp, normalize_phone


# ─── 1. MISE À JOUR de DriverProfileView ─────────────────────────────────────
# Dans la méthode patch() existante, accepter aussi le champ `phone`.
# Voici le PATCH complet à utiliser :

class DriverProfileView(APIView):
    """
    GET  : renvoie le profil chauffeur courant (statut, photo, téléphone).
    PATCH: met à jour la photo et/ou le téléphone.
    """
    parser_classes = [__import__('rest_framework.parsers', fromlist=['MultiPartParser', 'FormParser']).MultiPartParser,
                      __import__('rest_framework.parsers', fromlist=['MultiPartParser', 'FormParser']).FormParser]

    def get(self, request):
        session_id = _get_session_id(request)
        if not session_id:
            return Response({'error': 'Header X-Session-Id manquant'}, status=400)
        profile, _ = DriverProfile.objects.get_or_create(session_id=session_id)
        return Response({
            'session_id':          profile.session_id,
            'verification_status': profile.verification_status,
            'is_verified':         profile.is_verified,
            'has_submitted_docs':  profile.has_submitted_docs,
            'rejection_reason':    profile.rejection_reason or '',
            'submitted_at':        profile.submitted_at,
            'verified_at':         profile.verified_at,
            'profile_photo_url':   profile.profile_photo.url if profile.profile_photo else None,
            'phone':               profile.phone or '',
            'phone_registered':    bool(profile.phone),
        })

    def patch(self, request):
        session_id = _get_session_id(request)
        if not session_id:
            return Response({'error': 'Header X-Session-Id manquant'}, status=400)

        profile, _ = DriverProfile.objects.get_or_create(session_id=session_id)
        changed = False

        # ─── Photo ───────────────────────────────────────────────────────
        if 'profile_photo' in request.FILES:
            profile.profile_photo = request.FILES['profile_photo']
            changed = True

        # ─── Téléphone (NOUVEAU) ─────────────────────────────────────────
        # Accepter et normaliser le téléphone, le sauver sur ce profil.
        if 'phone' in request.data:
            raw_phone = request.data.get('phone', '')
            phone = normalize_phone(raw_phone)
            if raw_phone and not phone:
                return Response({'error': 'Numéro de téléphone invalide. '
                                          'Utilise le format international, ex: +237612345678.'},
                                status=400)
            profile.phone = phone or ''
            changed = True

        if changed:
            profile.save()
            cache.delete(f'driver_profile_v1:{session_id}')

        return Response({
            'profile_photo_url': profile.profile_photo.url if profile.profile_photo else None,
            'phone':             profile.phone or '',
        })


# ─── 2. NOUVELLE VUE : demander un code OTP ──────────────────────────────────

class DriverRecoveryRequestView(APIView):
    """
    POST /api/v1/chat/driver/recover/request/

    Body: { "phone": "+237612345678" }

    Sur le nouvel appareil, le chauffeur demande l'envoi d'un code OTP
    par WhatsApp à un téléphone qu'il a déjà associé à son compte.

    Toujours répond 200 même si le téléphone n'existe pas (anti-énumération).
    Rate-limit : 1 demande / 60 secondes / téléphone.
    """
    def post(self, request):
        new_session_id = _get_session_id(request)
        if not new_session_id:
            return Response({'error': 'Header X-Session-Id manquant'}, status=400)

        phone = normalize_phone(request.data.get('phone', ''))
        if not phone:
            return Response({'error': 'Numéro de téléphone invalide.'}, status=400)

        # Rate limit par téléphone (anti-spam)
        rate_key = f'otp_rate:{phone}'
        if cache.get(rate_key):
            return Response(
                {'error': 'Veuillez patienter avant de redemander un code.'},
                status=429
            )
        cache.set(rate_key, 1, 60)  # 1 minute

        # Rate limit global par IP (anti-bruteforce)
        client_ip = _get_client_ip(request)
        ip_key = f'otp_ip_rate:{client_ip}'
        attempts_today = cache.get(ip_key, 0)
        if attempts_today > 10:
            return Response({'error': 'Trop de demandes. Réessaie plus tard.'},
                            status=429)
        cache.set(ip_key, attempts_today + 1, 86400)  # 24h

        # Récupérer le profil cible — réponse identique si introuvable (anti-énum.)
        target = DriverProfile.objects.filter(
            phone=phone,
            verification_status=DriverProfile.APPROVED,
        ).first()

        if target:
            # Invalider d'éventuels OTP en cours pour ce téléphone
            DriverPhoneOTP.objects.filter(phone=phone, used=False).update(used=True)

            # Générer un code à 6 chiffres
            code = f'{random.randint(0, 999999):06d}'
            DriverPhoneOTP.objects.create(
                phone=phone,
                code_hash=make_password(code),
                new_session_id=new_session_id,
                expires_at=timezone.now() + timedelta(minutes=10),
                ip_address=client_ip,
            )
            # Envoyer par WhatsApp (langue préférée du client si dispo)
            lang = (request.headers.get('Accept-Language', 'fr')[:2] or 'fr').lower()
            send_whatsapp_otp(phone, code, lang=lang)

        # Réponse uniforme — ne révèle pas si le compte existe
        return Response({
            'message': 'Si un compte est associé à ce numéro, un code a été envoyé via WhatsApp.',
            'expires_in_seconds': 600,
        })


# ─── 3. NOUVELLE VUE : vérifier le code OTP et transférer le profil ──────────

class DriverRecoveryVerifyView(APIView):
    """
    POST /api/v1/chat/driver/recover/verify/

    Body: { "phone": "+237612345678", "code": "123456" }

    Vérifie le code OTP et transfère le DriverProfile du chauffeur vers
    le nouveau session_id (celui du header X-Session-Id).
    """
    def post(self, request):
        new_session_id = _get_session_id(request)
        if not new_session_id:
            return Response({'error': 'Header X-Session-Id manquant'}, status=400)

        phone = normalize_phone(request.data.get('phone', ''))
        code = str(request.data.get('code', '')).strip()

        if not phone or not code.isdigit() or len(code) != 6:
            return Response({'error': 'Téléphone ou code invalide.'}, status=400)

        otp = DriverPhoneOTP.objects.filter(
            phone=phone,
            new_session_id=new_session_id,
            used=False,
        ).order_by('-created_at').first()

        if not otp or not otp.is_valid:
            return Response({'error': 'Code invalide ou expiré.'}, status=400)

        otp.attempts += 1

        if not check_password(code, otp.code_hash):
            otp.save()
            remaining = max(0, 5 - otp.attempts)
            return Response(
                {'error': 'Code incorrect.', 'attempts_remaining': remaining},
                status=400
            )

        # ─── Code OK : transférer le DriverProfile ───────────────────────
        with transaction.atomic():
            profile = DriverProfile.objects.select_for_update().filter(
                phone=phone, verification_status=DriverProfile.APPROVED
            ).first()
            if not profile:
                otp.used = True
                otp.save()
                return Response({'error': 'Compte introuvable.'}, status=404)

            old_session_id = profile.session_id

            # Si un DriverProfile vide existe déjà pour le nouveau session_id,
            # on le supprime pour éviter le conflit d'unicité.
            DriverProfile.objects.filter(session_id=new_session_id)\
                                 .exclude(pk=profile.pk).delete()

            profile.session_id = new_session_id
            profile.save()

            otp.used = True
            otp.save()

        # Invalider les caches des deux session_id
        cache.delete(f'driver_profile_v1:{old_session_id}')
        cache.delete(f'driver_profile_v1:{new_session_id}')

        return Response({
            'message':             'Compte récupéré avec succès.',
            'session_id':          profile.session_id,
            'verification_status': profile.verification_status,
            'is_verified':         profile.is_verified,
            'profile_photo_url':   profile.profile_photo.url if profile.profile_photo else None,
            'phone':               profile.phone,
        })


# ─── URLs (à AJOUTER dans core_apps/chat/urls.py) ─────────────────────────────
"""
from .views import (
    DriverProfileView, DriverDocumentsView,
    DriverRecoveryRequestView, DriverRecoveryVerifyView,
)

urlpatterns += [
    path('driver/profile/',         DriverProfileView.as_view(),         name='driver-profile'),
    path('driver/documents/',       DriverDocumentsView.as_view(),       name='driver-documents'),
    path('driver/recover/request/', DriverRecoveryRequestView.as_view(), name='driver-recover-request'),
    path('driver/recover/verify/',  DriverRecoveryVerifyView.as_view(),  name='driver-recover-verify'),
]
""" 

class DriverDocumentsView(APIView):
    parser_classes = [MultiPartParser, FormParser]
 
    def post(self, request):
        session_id = _get_session_id(request)
        if not session_id:
            return Response({'error': 'Header X-Session-Id manquant'}, status=400)
 
        profile, _ = DriverProfile.objects.get_or_create(session_id=session_id)
 
        if profile.verification_status == DriverProfile.APPROVED:
            return Response({'error': 'Compte déjà vérifié.'}, status=400)
 
        doc_type = request.data.get('id_document_type', 'national_id')
        valid_types = [c[0] for c in DriverProfile._meta.get_field('id_document_type').choices]
        if doc_type not in valid_types:
            return Response({'error': 'Type de document invalide.'}, status=400)
 
        if 'id_document_front' not in request.FILES:
            return Response({'error': 'Le recto est obligatoire.'}, status=400)
 
        profile.id_document_type  = doc_type
        profile.id_document_front = request.FILES['id_document_front']
        if 'id_document_back' in request.FILES:
            profile.id_document_back = request.FILES['id_document_back']
        profile.verification_status = DriverProfile.PENDING
        profile.submitted_at        = timezone.now()
        profile.rejection_reason    = ''
        profile.save()
 
        try:
            from django.core.cache import cache
            cache.delete(f'driver_profile_v1:{session_id}')
        except Exception:
            pass
 
        return Response({
            'message':             'Documents soumis avec succès.',
            'verification_status': profile.verification_status,
            'submitted_at':        profile.submitted_at,
        }, status=status.HTTP_201_CREATED)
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
    id = serializers.UUIDField(format='hex_verbose')
    url = serializers.SerializerMethodField()

    class Meta:
        model = Media
        fields = ['id', 'url', 'mime_type', 'media_type', 'thumbnail_url']

    def get_url(self, obj):
        request = self.context.get('request')
        if obj.file and request:
            return request.build_absolute_uri(obj.file.url)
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
            return obj.session_id == request.session.get('session_id', '')
        return False

    def to_representation(self, instance):
        data = super().to_representation(instance)
        threshold = settings.GHOSTIO.get('REPORT_THRESHOLD', 3)
        if instance.is_moderated or instance.report_count >= threshold:
            data['text'] = '[Masqué par la modération]'
            data['is_moderated'] = True
        return data


# Remplacez la classe IdentityView dans core_apps/chat/views.py par celle-ci :


class IdentityView(APIView):
    """
    Génère ou récupère l'identité anonyme selon le rôle (driver/passenger).
    GET  /api/v1/identity/            → retourne l'identité courante de la session
    POST /api/v1/identity/            → crée/régénère avec { role, emoji?, color? }
    POST /api/v1/identity/regenerate/ → régénère (même rôle)
    """

    DRIVER_ADJECTIVES = [
        'Driver',
    ]
    DRIVER_NOUNS = [
        'Driver', 'Rider', 'Pilot', 'Courier', 'Shuttle',
        'Viper', 'Titan', 'Ace', 'Vector', 'Pulse',
    ]
    DRIVER_EMOJIS = ['📢', ]

    PASSENGER_ADJECTIVES = [
        'Passenger', 
    ]
    PASSENGER_NOUNS = [
        'Nomad', 'Traveler', 'Explorer', 'Rider', 'Passenger',
        'Maven', 'Node', 'Scout', 'Guest', 'Wanderer',
    ]
    PASSENGER_EMOJIS = ['👤',]

    COLORS = [
        '#7c6af7', '#00d4ff', '#6af7c4', '#f76a8c', '#f7c26a',
        '#6aaff7', '#ff0055', '#a2ff00', '#ffffff', '#a06af7',
        '#00ff94', '#f76af7',
    ]

    VALID_ROLES = ['driver', 'passenger']

    def _generate_identity(self, role='passenger', emoji=None, color=None):
        """
        Génère une identité.
        Si emoji/color sont fournis (choix utilisateur), on les utilise.
        Sinon on en génère aléatoirement.
        """
        if role == 'driver':
            adj  = random.choice(self.DRIVER_ADJECTIVES)
            noun = random.choice(self.DRIVER_NOUNS)
            default_emoji = random.choice(self.DRIVER_EMOJIS)
            default_color = "#0ea5e9"
        else:
            adj  = random.choice(self.PASSENGER_ADJECTIVES)
            noun = random.choice(self.PASSENGER_NOUNS)
            default_emoji = random.choice(self.PASSENGER_EMOJIS)
            default_color = "#27ae60"

        num = random.randint(100, 999)

        return {
            'pseudo':     f'{adj}_{num}',
            # ✅ Utiliser l'emoji/color du client s'ils sont fournis et valides
            'emoji':      emoji if emoji else default_emoji,
            'color':      color if color and color.startswith('#') else default_color,
            'role':       role,
            'session_id': uuid.uuid4().hex,
        }

    def get(self, request):
        """Retourne l'identité stockée en session Django."""
        if not request.session.session_key:
            request.session.create()

        identity = request.session.get('identity')
        if not identity:
            role = request.session.get('role', 'passenger')
            identity = self._generate_identity(role)
            request.session['identity']   = identity
            request.session['session_id'] = identity['session_id']
            request.session.modified = True
            request.session.save()

        return Response(identity)

    def post(self, request):
        """
        Crée ou régénère une identité.
        Body : { role?: 'driver'|'passenger', emoji?: str, color?: str }

        L'identité retournée est EXACTEMENT celle stockée en session.
        Le frontend doit utiliser ce retour comme source de vérité.
        """
        current = request.session.get('identity', {})

        # Rôle : priorité au body, sinon session, sinon passenger
        role = request.data.get('role') or current.get('role', 'passenger')
        if role not in self.VALID_ROLES:
            role = 'passenger'

        # Emoji et color optionnels depuis le client
        emoji = request.data.get('emoji') or None
        color = request.data.get('color') or None

        identity = self._generate_identity(role, emoji=emoji, color=color)

        # Sauvegarder en session Django
        request.session['identity']   = identity
        request.session['session_id'] = identity['session_id']
        request.session['role']       = role
        request.session.modified = True
        request.session.save()

        return Response(identity)

class RoomViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Room.objects.filter(is_active=True)
    serializer_class = RoomSerializer
    lookup_field = 'slug'

    @action(detail=True, methods=['get'])
    def messages(self, request, slug=None):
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
    serializer_class = MessageSerializer

    def get_session_id(self, request):
        return request.session.get('session_id', request.session.session_key or 'anonymous')

    @action(detail=True, methods=['post'], url_path='react')
    def react(self, request, pk=None):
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
        return Response({'reported': True, 'moderated': message.is_moderated})


class MediaUploadView(APIView):
    """
    Upload de médias éphémères — images ET vidéos.
    POST /api/v1/media/upload/ (multipart/form-data)
    """
    parser_classes = [MultiPartParser, FormParser]

    # Tailles max différenciées
    MAX_IMAGE_SIZE = settings.GHOSTIO.get('MAX_UPLOAD_SIZE_MB', 10) * 1024 * 1024
    MAX_VIDEO_SIZE = settings.GHOSTIO.get('MAX_VIDEO_SIZE_MB', 50) * 1024 * 1024

    def post(self, request):
        file = request.FILES.get('file')
        room_slug = request.data.get('room_slug')
        session_id = request.session.get('session_id', 'anonymous')

        if not file:
            return Response({'error': 'Aucun fichier fourni'}, status=400)

        mime = file.content_type

        # ── Validation type ──────────────────────────────
        if mime not in Media.ALLOWED_TYPES:
            return Response({
                'error': f'Type non autorisé. Acceptés : {", ".join(Media.ALLOWED_TYPES)}'
            }, status=400)

        # ── Validation taille selon type ─────────────────
        is_video = mime in Media.ALLOWED_VIDEO_TYPES
        max_size = self.MAX_VIDEO_SIZE if is_video else self.MAX_IMAGE_SIZE
        max_label = f'{settings.GHOSTIO.get("MAX_VIDEO_SIZE_MB", 50)} Mo' if is_video \
                    else f'{settings.GHOSTIO.get("MAX_UPLOAD_SIZE_MB", 10)} Mo'

        if file.size > max_size:
            return Response({'error': f'Fichier trop volumineux (max {max_label})'}, status=400)

        # ── Salon ─────────────────────────────────────────
        try:
            room = Room.objects.get(slug=room_slug, is_active=True)
        except Room.DoesNotExist:
            return Response({'error': 'Salon introuvable'}, status=404)

        # ── Création ──────────────────────────────────────
        media = Media(
            room=room,
            session_id=session_id,
            mime_type=mime,
            file_size=file.size,
            media_type=Media.MEDIA_TYPE_VIDEO if is_video else Media.MEDIA_TYPE_IMAGE,
        )
        media.file = file   # après instanciation pour que is_video soit défini pour upload_to
        media.save()

        serializer = MediaSerializer(media, context={'request': request})
        return Response(serializer.data, status=201)

class OnlineCountView(APIView):
    def get(self, request):
        rooms = Room.objects.filter(is_active=True)
        # On récupère la liste des pseudos stockée en cache pour chaque room
        online_data = {
            r.slug: cache.get(f'room:{r.slug}:users', []) 
            for r in rooms
        }
        return Response(online_data)
        

# Ajoutez ces éléments dans core_apps/chat/views.py
# (à la fin du fichier existant)

# ─── Contact ─────────────────────────────────────────────────────────────────

class ContactView(APIView):
    """
    Formulaire de contact.
    POST /api/v1/contact/
    Body: { email?, subject, message }
    """
    VALID_SUBJECTS = ['bug', 'abuse', 'suggestion', 'legal', 'other']
    MAX_MESSAGE_LEN = 2000

    def post(self, request):
        email   = request.data.get('email', '').strip()[:254]
        subject = request.data.get('subject', '').strip()
        message = request.data.get('message', '').strip()

        # Validation
        if not subject or not message:
            return Response(
                {'error': 'subject et message sont requis'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if subject not in self.VALID_SUBJECTS:
            return Response(
                {'error': 'Sujet invalide'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if len(message) > self.MAX_MESSAGE_LEN:
            return Response(
                {'error': f'Message trop long (max {self.MAX_MESSAGE_LEN} caractères)'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Anti-spam : rate limit par IP
        ip = self._get_ip(request)
        cache_key = f'contact_ratelimit:{ip}'
        if cache.get(cache_key):
            return Response(
                {'error': 'Trop de messages. Attendez avant de renvoyer.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )
        cache.set(cache_key, True, timeout=300)  # 5 minutes entre chaque envoi

        # Envoi email (utilise le backend Django configuré)
        try:
            from django.core.mail import send_mail
            from django.conf import settings as django_settings

            subject_labels = {
                'bug': '[BUG]',
                'abuse': '[ABUS]',
                'suggestion': '[SUGGESTION]',
                'legal': '[LEGAL]',
                'other': '[CONTACT]',
            }

            full_subject = f"{subject_labels.get(subject, '[CONTACT]')} Ghost.io — {subject}"
            body = f"""
Nouveau message via le formulaire de contact Ghost.io

Sujet : {subject}
Email expéditeur : {email or 'Non renseigné'}
IP : {ip}
---

{message}
            """.strip()

            send_mail(
                subject=full_subject,
                message=body,
                from_email=django_settings.DEFAULT_FROM_EMAIL,
                recipient_list=[django_settings.CONTACT_EMAIL],
                fail_silently=False,
            )
        except Exception as e:
            import logging
            logger = logging.getLogger('chat')
            logger.error(f'[Contact] Email send failed: {e}')
            # On ne bloque pas l'utilisateur si l'email échoue en dev
            # En prod, remonter l'erreur
            if not django_settings.DEBUG:
                return Response(
                    {'error': 'Échec de l\'envoi. Réessayez plus tard.'},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE
                )

        return Response({'success': True}, status=status.HTTP_201_CREATED)

    def _get_ip(self, request):
        x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded:
            return x_forwarded.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', '0.0.0.0')


# ─── Dans core_apps/chat/urls.py, ajoutez : ──────────────────────────────────
# from .views import ContactView
# path('contact/', ContactView.as_view(), name='api_contact'),
#
# Dans settings.py, ajoutez :
# CONTACT_EMAIL = 'contact@ghost.io'
# DEFAULT_FROM_EMAIL = 'noreply@ghost.io'


# ══════════════════════════════════════════════════════════════════════
# FICHIER : core_apps/chat/views.py  — ajouter cette vue
# ══════════════════════════════════════════════════════════════════════

class DeleteSessionView(APIView):
    """
    POST /api/v1/chat/session/delete/
    Header requis : X-Session-Id: <identity.session_id>

    Supprime côté serveur :
    - La session Django (cookie)
    - Le cache Redis du NearbyConsumer (nearby_v2: + active_sessions)
    - Le cache du DriverProfile (driver_profile_v1:)
    """
    def post(self, request):
        session_id = (
            request.headers.get('X-Session-Id', '')
            or request.data.get('session_id', '')
        ).strip()

        # 1. Vider le cache Redis lié à ce session_id
        try:
            from django.core.cache import cache
            cache.delete(f'nearby_v2:{session_id}')
            cache.delete(f'driver_profile_v1:{session_id}')
            # Retirer de la liste des sessions actives
            active = cache.get('nearby_active_sessions') or set()
            active.discard(session_id)
            cache.set('nearby_active_sessions', active, timeout=150)
        except Exception:
            pass

        # 2. Invalider la session Django
        try:
            request.session.flush()
        except Exception:
            pass

        return Response({'success': True, 'message': 'Session supprimée.'})