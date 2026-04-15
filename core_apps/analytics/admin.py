from django.contrib import admin
from django.utils.html import format_html
from django.db.models import Count
from .models import PageView, Event, RoomActivity, MapSession

@admin.register(PageView)
class PageViewAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'session_id_short', 'colored_role', 'path', 'device_icon', 'duration_s')
    list_filter = ('role', 'device', 'created_at', 'browser')
    search_fields = ('session_id', 'path')
    readonly_fields = ('created_at',)
    date_hierarchy = 'created_at'

    def session_id_short(self, obj):
        return f"{obj.session_id[:8]}..." if obj.session_id else "-"
    session_id_short.short_description = "Session"

    def colored_role(self, obj):
        colors = {'driver': '#2ecc71', 'passenger': '#3498db', 'unknown': '#95a5a6'}
        label = dict(obj._meta.get_field('role').choices).get(obj.role, obj.role)
        return format_html(
            '<span style="background: {}; color: white; padding: 2px 8px; border-radius: 10px; font-size: 10px; font-weight: bold; text-transform: uppercase;">{}</span>',
            colors.get(obj.role, '#ccc'),
            label
        )
    colored_role.short_description = "Rôle"

    def device_icon(self, obj):
        icons = {'mobile': '📱', 'desktop': '💻', 'tablet': '📟'}
        return f"{icons.get(obj.device, '❓')} {obj.device}"
    device_icon.short_description = "Appareil"


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'event_type_display', 'colored_role', 'session_id_short', 'label', 'value_badge')
    list_filter = ('event_type', 'role', 'created_at')
    search_fields = ('session_id', 'label', 'metadata')
    date_hierarchy = 'created_at'

    def event_type_display(self, obj):
        return dict(obj.TYPES).get(obj.event_type, obj.event_type)
    event_type_display.short_description = "Événement"

    def value_badge(self, obj):
        if obj.value is None: return "-"
        return format_html('<b style="color: #e67e22;">{}</b>', obj.value)
    value_badge.short_description = "Valeur"

    def colored_role(self, obj):
        color = '#2ecc71' if obj.role == 'driver' else '#3498db' if obj.role == 'passenger' else '#95a5a6'
        return format_html('<span style="color: {}; font-weight: bold;">● {}</span>', color, obj.role)
    colored_role.short_description = "Rôle"

    def session_id_short(self, obj):
        return obj.session_id[:8]
    session_id_short.short_description = "Sess."


@admin.register(RoomActivity)
class RoomActivityAdmin(admin.ModelAdmin):
    list_display = ('room_slug', 'colored_role', 'messages', 'duration_display', 'created_at')
    list_filter = ('room_slug', 'role', 'created_at')
    
    def duration_display(self, obj):
        if not obj.duration_s: return "-"
        return f"{obj.duration_s // 60}m {obj.duration_s % 60}s"
    duration_display.short_description = "Durée"

    def colored_role(self, obj):
        color = '#2ecc71' if obj.role == 'driver' else '#3498db'
        return format_html('<span style="border-left: 4px solid {}; padding-left: 8px;">{}</span>', color, obj.role)


@admin.register(MapSession)
class MapSessionAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'session_id_short', 'colored_role', 'gps_status', 'nearby_count', 'interaction_rate')
    list_filter = ('had_gps', 'role', 'created_at')

    def gps_status(self, obj):
        return format_html('✅' if obj.had_gps else '❌')
    gps_status.short_description = "GPS"

    def interaction_rate(self, obj):
        """Calcule le taux d'engagement sur la carte."""
        if obj.nearby_count == 0: return "0%"
        rate = (obj.actions_taken / obj.nearby_count) * 100
        return f"{rate:.1f}%"
    interaction_rate.short_description = "Engagement"

    def colored_role(self, obj):
        color = '#2ecc71' if obj.role == 'driver' else '#3498db'
        return format_html('<b style="color: {}">{}</b>', color, obj.role.upper())

    def session_id_short(self, obj):
        return obj.session_id[:8]