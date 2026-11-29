"""
Global context processor — injects SiteSettings and the signed-in visitor into every template.
"""
from django.conf import settings as django_settings

from .services import SiteSettingsService


def site_settings(request):
    """
    Adds to all template contexts:
    ``site_settings``;
    ``viewer`` — who is signed in (interactions.identity.Actor: a Telegram visitor or a Google
    account), None for a guest; looked up once per request;
    ``tg_profile`` — the viewer's TelegramEntity (None for a guest or a Google account);
    ``telegram_bot_username`` and ``google_client_id`` — what the sign-in widgets need;
    ``site_languages`` — (code, name) with every name in its OWN language, for the language switch
    (the template tag ``get_available_languages`` would translate "English" into the page language).
    """
    from interactions.identity import current_actor  # lazy: core must not import interactions at load

    viewer = current_actor(request)
    return {
        "site_settings":        SiteSettingsService.get(),
        "viewer":               viewer,
        "tg_profile":           viewer.telegram if viewer else None,
        "telegram_bot_username": django_settings.TELEGRAM_BOT_USERNAME,
        "google_client_id":     django_settings.GOOGLE_OAUTH_CLIENT_ID,
        "site_languages":       django_settings.LANGUAGES,
    }
