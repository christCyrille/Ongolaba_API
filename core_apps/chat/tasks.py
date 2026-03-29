"""
Tâches Celery - Ghost.io
Nettoyage automatique des messages et médias expirés.
"""

import logging
import os
from celery import shared_task
from django.utils import timezone

logger = logging.getLogger('chat')


@shared_task(name='chat.tasks.cleanup_expired_messages')
def cleanup_expired_messages():
    """
    Supprime les messages dont la date d'expiration est dépassée.
    Exécutée toutes les heures via Celery Beat.
    """
    from chat.models import Message

    expired = Message.objects.filter(
        expires_at__lt=timezone.now(),
        is_deleted=False
    )
    count = expired.count()
    expired.update(is_deleted=True)

    logger.info(f'[Cleanup] {count} messages expirés supprimés')
    return {'deleted_messages': count}


@shared_task(name='chat.tasks.cleanup_expired_media')
def cleanup_expired_media():
    """
    Supprime les fichiers médias expirés du disque et de la DB.
    """
    from chat.models import Media

    expired = Media.objects.filter(
        expires_at__lt=timezone.now(),
        is_deleted=False
    )
    count = 0
    for media in expired:
        try:
            if media.file and os.path.exists(media.file.path):
                os.remove(media.file.path)
            media.is_deleted = True
            media.save(update_fields=['is_deleted'])
            count += 1
        except Exception as e:
            logger.error(f'Erreur suppression média {media.id}: {e}')

    logger.info(f'[Cleanup] {count} médias expirés supprimés')
    return {'deleted_media': count}


@shared_task(name='chat.tasks.purge_old_deleted')
def purge_old_deleted():
    """
    Purge définitive des enregistrements logiquement supprimés (> 48h).
    """
    from chat.models import Message, Media
    from datetime import timedelta

    cutoff = timezone.now() - timedelta(hours=48)

    msgs = Message.objects.filter(is_deleted=True, expires_at__lt=cutoff)
    msg_count = msgs.count()
    msgs.delete()

    medias = Media.objects.filter(is_deleted=True, expires_at__lt=cutoff)
    media_count = medias.count()
    medias.delete()

    logger.info(f'[Purge] {msg_count} messages, {media_count} médias purgés définitivement')
    return {'purged_messages': msg_count, 'purged_media': media_count}
