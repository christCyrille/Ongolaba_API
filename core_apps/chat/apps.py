# chat/apps.py
from django.apps import AppConfig


class ChatConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'core_apps.chat'
    verbose_name = 'Ghost.io Chat'

    def ready(self):
        from django.conf import settings
        self._create_default_rooms()

    def _create_default_rooms(self):
        try:
            from chat.models import Room
            for room_data in __import__('django.conf', fromlist=['settings']).settings.GHOSTIO.get('DEFAULT_ROOMS', []):
                Room.objects.get_or_create(
                    slug=room_data['slug'],
                    defaults={
                        'name': room_data['name'],
                        'description': room_data.get('description', ''),
                    }
                )
        except Exception:
            pass  # Ignore si la DB n'est pas encore migrée
