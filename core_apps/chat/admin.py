# chat/admin.py
from django.contrib import admin
from .models import Room, Message, Media, Reaction, Report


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
