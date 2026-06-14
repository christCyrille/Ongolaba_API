# core_apps/chat/whatsapp.py
"""
Envoi de messages WhatsApp pour la récupération de compte.

Trois implémentations possibles, sélectionnées via settings.WHATSAPP_PROVIDER :
  - 'stub'    : log dans la console (dev local, aucun envoi réel)
  - 'meta'    : WhatsApp Cloud API (Meta) - recommandé en prod
  - 'twilio'  : Twilio WhatsApp Business API

À configurer dans base.py / production.py :

    WHATSAPP_PROVIDER = 'stub'   # ou 'meta' / 'twilio'

    # Si 'meta' :
    WHATSAPP_META_PHONE_ID = '...'
    WHATSAPP_META_TOKEN    = '...'

    # Si 'twilio' :
    TWILIO_ACCOUNT_SID  = '...'
    TWILIO_AUTH_TOKEN   = '...'
    TWILIO_WHATSAPP_FROM = 'whatsapp:+14155238886'
"""
import logging
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


def send_whatsapp_otp(phone: str, code: str, lang: str = 'fr') -> bool:
    """
    Envoie un code OTP par WhatsApp à `phone` (format E.164, ex: +237612345678).
    Retourne True si l'envoi a réussi, False sinon (l'appelant logge le détail).
    """
    provider = getattr(settings, 'WHATSAPP_PROVIDER', 'stub')

    text = _build_message(code, lang)

    if provider == 'stub':
        return _send_stub(phone, text, code)
    if provider == 'meta':
        return _send_meta(phone, text)
    if provider == 'twilio':
        return _send_twilio(phone, text)

    logger.error("WHATSAPP_PROVIDER inconnu : %s", provider)
    return False


# ─── Composition du message ──────────────────────────────────────────────────
_TEMPLATES = {
    'fr': "🔐 Ongolaba\nTon code de récupération est : *{code}*\nIl expire dans 10 minutes.\nNe le partage avec personne.",
    'en': "🔐 Ongolaba\nYour recovery code is: *{code}*\nIt expires in 10 minutes.\nDo not share it with anyone.",
    'es': "🔐 Ongolaba\nTu código de recuperación es: *{code}*\nExpira en 10 minutos.\nNo lo compartas con nadie.",
    'de': "🔐 Ongolaba\nDein Wiederherstellungscode lautet: *{code}*\nEr läuft in 10 Minuten ab.\nTeile ihn nicht mit anderen.",
    'pt': "🔐 Ongolaba\nO seu código de recuperação é: *{code}*\nExpira em 10 minutos.\nNão o partilhe com ninguém.",
    'ar': "🔐 أُنغولابا\nرمز الاسترداد الخاص بك هو: *{code}*\nسينتهي خلال 10 دقائق.\nلا تشاركه مع أي شخص.",
}


def _build_message(code: str, lang: str) -> str:
    tpl = _TEMPLATES.get(lang, _TEMPLATES['fr'])
    return tpl.format(code=code)


# ─── Implémentations ─────────────────────────────────────────────────────────

def _send_stub(phone: str, text: str, code: str) -> bool:
    """Aucun envoi réel — utile en dev pour récupérer le code dans les logs."""
    logger.warning(
        "═══════════════════════════════════════\n"
        "[WhatsApp STUB] → %s\n"
        "Code OTP : %s\n"
        "Message :\n%s\n"
        "═══════════════════════════════════════",
        phone, code, text
    )
    return True


def _send_meta(phone: str, text: str) -> bool:
    """
    WhatsApp Cloud API (Meta Business).
    Documentation : https://developers.facebook.com/docs/whatsapp/cloud-api
    """
    phone_id = getattr(settings, 'WHATSAPP_META_PHONE_ID', '')
    token    = getattr(settings, 'WHATSAPP_META_TOKEN', '')
    if not phone_id or not token:
        logger.error("WHATSAPP_META_PHONE_ID/TOKEN non configurés")
        return False

    url = f"https://graph.facebook.com/v18.0/{phone_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type":  "application/json",
    }
    # On envoie sans le + initial selon la convention WhatsApp Cloud
    to = phone.lstrip('+')
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text, "preview_url": False},
    }
    try:
        r = requests.post(url, headers=headers, json=payload, timeout=8)
        if r.status_code == 200:
            return True
        logger.error("WhatsApp Meta %s : %s", r.status_code, r.text[:200])
        return False
    except requests.RequestException as e:
        logger.error("WhatsApp Meta exception : %s", e)
        return False


def _send_twilio(phone: str, text: str) -> bool:
    """
    Twilio WhatsApp Business API.
    Documentation : https://www.twilio.com/docs/whatsapp/api
    Requiert : pip install twilio
    """
    try:
        from twilio.rest import Client
    except ImportError:
        logger.error("Twilio non installé : pip install twilio")
        return False

    sid       = getattr(settings, 'TWILIO_ACCOUNT_SID', '')
    auth      = getattr(settings, 'TWILIO_AUTH_TOKEN', '')
    from_addr = getattr(settings, 'TWILIO_WHATSAPP_FROM', '')
    if not all([sid, auth, from_addr]):
        logger.error("TWILIO_* non configurés")
        return False

    try:
        client = Client(sid, auth)
        client.messages.create(
            body=text,
            from_=from_addr,
            to=f'whatsapp:{phone}',
        )
        return True
    except Exception as e:
        logger.error("WhatsApp Twilio exception : %s", e)
        return False


# ─── Normalisation du téléphone ──────────────────────────────────────────────
def normalize_phone(raw: str) -> str:
    """
    Normalise un numéro vers E.164 sommaire :
      - retire espaces, tirets, parenthèses, points
      - s'assure du + initial
    Renvoie '' si le résultat n'est pas un numéro plausible.
    """
    if not raw:
        return ''
    s = ''.join(c for c in raw if c.isdigit() or c == '+')
    if not s.startswith('+'):
        # On considère qu'un numéro sans + commençant par 00 utilise le format international
        if s.startswith('00'):
            s = '+' + s[2:]
        else:
            return ''  # On refuse les numéros locaux ambigus
    digits = s[1:]
    if not (8 <= len(digits) <= 15) or not digits.isdigit():
        return ''
    return s
