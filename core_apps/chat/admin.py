# chat/admin.py
from django.contrib import admin
from .models import Room, Message, Media, DriverProfile, Report

# core_apps/chat/admin.py  — remplacer/compléter le fichier existant
from django.utils import timezone
from django.utils.html import format_html


@admin.register(DriverProfile)
class DriverProfileAdmin(admin.ModelAdmin):
    list_display   = (
        'session_short', 'verification_status', 'id_document_type',
        'photo_thumb', 'submitted_at', 'verified_at',
    )
    list_filter    = ('verification_status', 'id_document_type')
    search_fields  = ('session_id',)
    readonly_fields = (
        'session_id', 'submitted_at', 'verified_at',
        'profile_photo_preview', 'id_front_preview', 'id_back_preview',
    )
    actions = ['approve_drivers', 'reject_drivers']

    fieldsets = (
        ('Identité', {
            'fields': ('session_id', 'submitted_at'),
        }),
        ('Photo de profil', {
            'fields': ('profile_photo', 'profile_photo_preview'),
        }),
        ("Pièces d'identité", {
            'fields': (
                'id_document_type',
                'id_document_front', 'id_front_preview',
                'id_document_back',  'id_back_preview',
            ),
        }),
        ('Vérification', {
            'fields': ('verification_status', 'verified_at', 'rejection_reason'),
        }),
    )

    # ── Colonnes personnalisées ───────────────────────────────────────────────
    @admin.display(description='Session')
    def session_short(self, obj):
        return obj.session_id[:14] + '…'

    @admin.display(description='Photo')
    def photo_thumb(self, obj):
        if obj.profile_photo:
            return format_html(
                '<img src="{}" style="width:40px;height:40px;'
                'border-radius:50%;object-fit:cover;" />',
                obj.profile_photo.url,
            )
        return '—'

    # ── Prévisualisations en lecture seule ───────────────────────────────────
    @admin.display(description='Aperçu photo de profil')
    def profile_photo_preview(self, obj):
        if obj.profile_photo:
            return format_html(
                '<img src="{}" style="max-width:200px;border-radius:8px;" />',
                obj.profile_photo.url,
            )
        return '—'

    @admin.display(description='Recto pièce identité')
    def id_front_preview(self, obj):
        if obj.id_document_front:
            return format_html(
                '<img src="{}" style="max-width:400px;border-radius:6px;" />',
                obj.id_document_front.url,
            )
        return '—'

    @admin.display(description='Verso pièce identité')
    def id_back_preview(self, obj):
        if obj.id_document_back:
            return format_html(
                '<img src="{}" style="max-width:400px;border-radius:6px;" />',
                obj.id_document_back.url,
            )
        return '—'

    # ── Actions bulk ─────────────────────────────────────────────────────────
    @admin.action(description='✅ Approuver les chauffeurs sélectionnés')
    def approve_drivers(self, request, queryset):
        updated = queryset.update(
            verification_status=DriverProfile.APPROVED,
            verified_at=timezone.now(),
            rejection_reason='',
        )
        self.message_user(request, f'{updated} chauffeur(s) approuvé(s).')

    @admin.action(description='❌ Refuser les chauffeurs sélectionnés')
    def reject_drivers(self, request, queryset):
        updated = queryset.update(
            verification_status=DriverProfile.REJECTED,
            rejection_reason='Documents insuffisants ou non conformes.',
        )
        self.message_user(request, f'{updated} chauffeur(s) refusé(s).')
@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ['name', 'slug', 'is_active', 'message_count', 'created_at']
    list_filter = ['is_active']
    search_fields = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ['pseudo', 'room', 'text_preview', 'is_deleted', 'is_moderated', 'created_at', 'expires_at']
    list_filter = ['room', 'is_deleted', 'is_moderated']
    search_fields = ['pseudo', 'text', 'session_id']
    readonly_fields = ['session_id', 'created_at', 'expires_at']
    actions = ['moderate_messages', 'delete_messages']

    def text_preview(self, obj):
        return obj.text[:60] + '...' if len(obj.text) > 60 else obj.text
    text_preview.short_description = 'Message'

    def moderate_messages(self, request, queryset):
        queryset.update(is_moderated=True)
    moderate_messages.short_description = 'Masquer les messages sélectionnés'

    def delete_messages(self, request, queryset):
        queryset.update(is_deleted=True)
    delete_messages.short_description = 'Supprimer les messages sélectionnés'


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ['message', 'session_id_short', 'reason', 'is_valid', 'created_at']
    list_filter = ['is_valid']
    readonly_fields = ['session_id', 'message', 'created_at']

    def session_id_short(self, obj):
        return obj.session_id[:8] + '...'
    session_id_short.short_description = 'Session'


@admin.register(Media)
class MediaAdmin(admin.ModelAdmin):
    list_display = ['id', 'room', 'mime_type', 'file_size_kb', 'is_deleted', 'expires_at']
    list_filter = ['room', 'is_deleted', 'mime_type']
    readonly_fields = ['session_id', 'created_at', 'expires_at']

    def file_size_kb(self, obj):
        return f'{obj.file_size // 1024} Ko'
    file_size_kb.short_description = 'Taille'


