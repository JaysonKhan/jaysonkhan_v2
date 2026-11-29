"""
High-level notification dispatcher.

Every public method accepts Django model instances, builds formatted
Telegram messages, checks user preferences, and delegates to
TelegramBotAPI.  All outbound calls run in daemon threads so the
caller (Django view / signal handler) is never blocked.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
from html import escape
from typing import Optional

from core.bot_i18n import t
from core.emoji import ce
from core.services import SiteSettingsService
from django.conf import settings
from interactions.identity import Actor, actor_of

from .lang import owner_lang, resolve_lang
from .telegram_api import TelegramBotAPI

logger = logging.getLogger('interactions.notifications')

DEFAULT_DOMAIN = 'https://jaysonkhan.com'


# ── Thread helper ────────────────────────────────────────────────────────────

def fire_and_forget(fn, *args, **kwargs):
    """Run *fn* in a daemon thread.  Exceptions are logged, never raised.

    Skipped entirely under `manage.py test`: daemon threads race the test
    database (SQLite "table is locked", flaky ERRORs in unrelated tests)
    and would hit the real Telegram API if a local token is configured.
    """
    if 'test' in sys.argv:
        return

    def _wrapper():
        try:
            fn(*args, **kwargs)
        except Exception as exc:
            logger.error('Notification thread error: %s', exc, exc_info=True)
    threading.Thread(target=_wrapper, daemon=True).start()


_EMAIL_RE = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')


def _hide_emails(text: str) -> str:
    """Telegram copies of a bug report never carry an e-mail address (the app logs the account's in account mode)."""
    return _EMAIL_RE.sub('[hidden]', text)


def _device_line(device) -> str:
    """`name · transport · rate` of one device from a bug report's device object; '—' when there is none."""
    if not isinstance(device, dict) or not isinstance(device.get('name'), str):
        return '—'
    parts = [device['name'][:80]]
    if isinstance(device.get('transport'), str):
        parts.append(device['transport'][:16])
    rate = device.get('sampleRate')
    if isinstance(rate, (int, float)) and not isinstance(rate, bool) and rate > 0:
        parts.append(f'{int(rate)} Hz')
    return ' · '.join(parts)


# ── Service ──────────────────────────────────────────────────────────────────

class NotificationService:
    """Orchestrates user DMs and admin-group logging."""

    def __init__(self):
        self.api = TelegramBotAPI()

    # ── User notifications ───────────────────────────────────────────────────

    def notify_reply(self, comment) -> None:
        """Notify the parent-comment author that someone replied."""
        if not comment.is_approved or comment.deleted_at:
            return
        parent = comment.reply_to or comment.parent
        # Only a Telegram author can be messaged by the bot; a Google author gets no DM.
        if not parent or not parent.author or parent.deleted_at or not parent.is_approved:
            return
        if comment.author_id == parent.author_id:
            return
        recipient = parent.author
        site = SiteSettingsService.get()
        if not self._should_notify(recipient, 'replies_enabled', site=site):
            return

        replier = escape(actor_of(comment).display_name)
        snippet = escape(comment.text[:200]) if comment.text else ''
        user_lang = resolve_lang(chat_id=recipient.telegram_id)

        text = t(
            'ntf.reply', user_lang,
            icon=ce('reply', '↩️'), name=replier, snippet=snippet,
        )
        fallback_url = f'{self._domain}{self._content_url(comment)}#comment-{comment.id}'
        reply_markup = self._deep_link_button(
            t('ntf.reply_btn', user_lang), f'c-{comment.id}', fallback_url, site=site,
        )
        self.api.send_message(
            recipient.telegram_id, text, reply_markup=reply_markup,
        )

    def notify_reaction(self, reaction, action: str) -> None:
        """
        Notify comment author about a reaction change.
        *action*: ``'added'`` or ``'removed'``.
        """
        comment = reaction.comment
        if not comment or not comment.author:  # a Google author gets no DM
            return
        if reaction.author_id and reaction.author_id == comment.author_id:
            return
        recipient = comment.author
        site = SiteSettingsService.get()
        if not self._should_notify(recipient, 'reactions_enabled', site=site):
            return

        reactor = escape(actor_of(reaction).display_name)
        sign = '+1' if action == 'added' else '-1'
        text = f'{sign} {reaction.emoji} — <b>{reactor}</b>'
        self.api.send_message(recipient.telegram_id, text)

    # ── Admin group logging ──────────────────────────────────────────────────

    def log_new_comment(self, comment) -> None:
        site = SiteSettingsService.get()
        if not getattr(site, 'admin_notify_comments', True):
            return
        author = escape(actor_of(comment).display_name)
        snippet = escape(comment.text[:200]) if comment.text else ''
        lang = owner_lang()
        text = t('adm.comment', lang, icon=ce('comment', '💬'), name=author)
        if snippet:
            text += f'\n{snippet}'
        fallback_url = f'{self._full_url(comment)}#comment-{comment.id}'
        button = self._deep_link_button(
            t('adm.view_comment', lang), f'c-{comment.id}', fallback_url, site=site,
        )
        photo_url = self._comment_image_url(comment)
        self._send_to_admin_group(
            text, actor_of(comment), 'comment',
            reply_markup=button, photo_url=photo_url, site=site,
        )

    def log_reply(self, comment) -> None:
        site = SiteSettingsService.get()
        if not getattr(site, 'admin_notify_replies', True):
            return
        parent = comment.reply_to or comment.parent
        if not parent:
            return
        author = escape(actor_of(comment).display_name)
        parent_author = escape(actor_of(parent).display_name)
        snippet = escape(comment.text[:200]) if comment.text else ''
        text = f'{ce("reply", "↩️")} <b>{author}</b> → <b>{parent_author}</b>:\n{snippet}' if snippet else f'{ce("reply", "↩️")} <b>{author}</b> → <b>{parent_author}</b>'
        fallback_url = f'{self._full_url(comment)}#comment-{comment.id}'
        button = self._deep_link_button(
            t('adm.view_reply', owner_lang()), f'c-{comment.id}', fallback_url, site=site,
        )
        photo_url = self._comment_image_url(comment)
        self._send_to_admin_group(
            text, actor_of(comment), 'reply',
            reply_markup=button, photo_url=photo_url, site=site,
        )

    def log_reaction(self, reaction, action: str) -> None:
        site = SiteSettingsService.get()
        if not getattr(site, 'admin_notify_reactions', True):
            return
        actor = escape(actor_of(reaction).display_name)
        comment_author = escape(actor_of(reaction.comment).display_name)
        lang = owner_lang()
        key = 'adm.reaction_added' if action == 'added' else 'adm.reaction_removed'
        text = t(key, lang, emoji=reaction.emoji, actor=actor, author=comment_author)
        comment = reaction.comment
        fallback_url = self._comment_anchor_url(comment)
        button = self._deep_link_button(
            t('adm.view_comment', lang), f'c-{comment.id}', fallback_url, site=site,
        )
        self._send_to_admin_group(text, actor_of(reaction), 'reaction', reply_markup=button, site=site)

    def log_like(self, like, action: str) -> None:
        site = SiteSettingsService.get()
        if not getattr(site, 'admin_notify_likes', True):
            return
        obj = like.content_object
        if not obj:
            return
        actor = escape(actor_of(like).display_name)
        title = self._content_title(obj)
        emoji = ce('like', '👍') if action == 'liked' else ce('unlike', '👎')
        lang = owner_lang()
        key = 'adm.liked' if action == 'liked' else 'adm.unliked'
        text = t(key, lang, emoji=emoji, actor=actor, title=escape(title))
        startapp = self._content_startapp(obj)
        fallback_url = ''
        if hasattr(obj, 'get_absolute_url'):
            fallback_url = f'{self._domain}{obj.get_absolute_url()}'
        button = self._deep_link_button(
            t('adm.view', lang), startapp, fallback_url, site=site,
        ) if (startapp or fallback_url) else None
        self._send_to_admin_group(text, actor_of(like), 'like', reply_markup=button, site=site)

    def log_new_user(self, profile) -> None:
        site = SiteSettingsService.get()
        if not getattr(site, 'admin_notify_new_users', True):
            return

        lang = owner_lang()

        # ── Entity type ───────────────────────────────────────────────────
        type_map = {
            'user': (ce('user', '👤'), t('adm.type_user', lang)),
            'bot': (ce('bot', '🤖'), t('adm.type_bot', lang)),
            'group': (ce('group', '👥'), t('adm.type_group', lang)),
            'supergroup': (ce('group', '👥'), t('adm.type_supergroup', lang)),
            'channel': (ce('channel_icon', '📢'), t('adm.type_channel', lang)),
        }
        emoji, type_label = type_map.get(
            profile.entity_type, (ce('user', '👤'), t('adm.type_unknown', lang)),
        )

        # ── Servis manbalarini erta so'rash (yangi vs qaytgan user uchun) ──
        svc_labels = {
            'site': t('adm.src_site', lang, icon=ce('web', '🌐')),
        }
        svc_action_labels = {
            'site': t('adm.src_site_action', lang, icon=ce('web', '🌐')),
        }
        try:
            from telegram.models import EntitySource
            sources = list(
                EntitySource.objects.filter(entity=profile)
                .order_by('-updated_at')
                .values_list('service', flat=True)
            )
        except Exception:
            sources = []
        is_returning = len(sources) > 1

        name = escape(profile.display_name)

        if is_returning:
            # Qaytgan user — yangi servisdan kirdi (sources ordered by -updated_at)
            new_service = sources[0] if sources else ''
            action = svc_action_labels.get(new_service, t('adm.src_found', lang, s=new_service))
            lines = [f'{ce("returning", "🔄")} <b>{name}</b> — {action}']
        else:
            lines = [t('adm.new_entity', lang, emoji=emoji, type=type_label.lower(), name=name)]

        # ── Asosiy ma'lumotlar ────────────────────────────────────────────
        username = profile.username
        info_parts = [f'{ce("id_badge", "🆔")} <code>{profile.telegram_id}</code>']
        if username:
            info_parts.append(f'@{escape(username)}')
        lines.append(' · '.join(info_parts))

        phone = profile.phone
        if phone:
            lines.append(f'{ce("phone", "📱")} <code>{escape(phone)}</code>')

        # ── Qaysi servislar orqali topilgan ──────────────────────────────
        if sources:
            src_str = ', '.join(svc_labels.get(s, s) for s in sources)
            lines.append(f'{ce("sources", "📡")} {src_str}')

        # ── Badgelar ──────────────────────────────────────────────────────
        badges = []
        if getattr(profile, 'is_premium', False):
            badges.append(f'{ce("premium", "⭐️")} Premium')
        if getattr(profile, 'is_verified', False):
            badges.append(f'{ce("verified", "✅")} {t("adm.badge_verified", lang)}')
        if getattr(profile, 'is_scam', False):
            badges.append(f'{ce("scam_warn", "⚠️")} SCAM')
        if getattr(profile, 'is_fake', False):
            badges.append(f'{ce("ban", "🚫")} FAKE')
        if badges:
            lines.append(' · '.join(badges))

        # ── Bio ───────────────────────────────────────────────────────────
        bio = getattr(profile, 'bio', '')
        if bio:
            lines.append(f'💬 <i>{escape(str(bio)[:120])}</i>')

        text = '\n'.join(lines)

        # ── Tugmalar ──────────────────────────────────────────────────────
        buttons = [
            [
                {'text': '⚙️ Admin', 'url': self._admin_entity_url(profile)},
                {'text': t('adm.btn_site', lang), 'url': self._domain},
            ]
        ]

        reply_markup = {'inline_keyboard': buttons}
        photo_url = profile.get_photo_url() or None
        self._send_to_admin_group(
            text, profile, 'new_user',
            reply_markup=reply_markup, photo_url=photo_url, site=site,
        )

    def log_contact_message(self, contact) -> None:
        site = SiteSettingsService.get()
        if not getattr(site, 'admin_notify_contacts', True):
            return
        name = escape(contact.name or '')
        email = escape(contact.email or '')
        subject = escape(contact.subject or '')
        body = escape((contact.message or '')[:300])
        lang = owner_lang()
        text = t(
            'adm.contact_new', lang, icon=ce('contact_msg', '📩'),
            name=name, email=email, subject=subject, body=body,
        )
        # A signed-in sender: say which identity it is (Telegram: name, @username and id; a Google
        # account: its name and row id — never its e-mail), and tie the note to it.
        sender = None
        if contact.telegram_id:
            sender = Actor(telegram=contact.telegram)
            username = f' @{escape(contact.telegram.username)}' if contact.telegram.username else ''
            who = f'{escape(sender.display_name)}{username} · Telegram <code>{contact.telegram.telegram_id}</code>'
        elif contact.account_id:
            sender = Actor(account=contact.account)
            who = f'{escape(sender.display_name)} · Google #{contact.account_id}'
        if sender:
            text += '\n' + t('adm.contact_account', lang, who=who)
        try:
            from django.urls import reverse
            path = reverse('admin:contact_contactmessage_changelist')
            admin_url = f'{self._domain}{path}'
        except Exception:
            admin_prefix = getattr(settings, 'ADMIN_URL_PREFIX', 'admin/').rstrip('/') + '/'
            admin_url = f'{self._domain}/{admin_prefix}contact/contactmessage/'
        button = {'inline_keyboard': [[{'text': t('adm.contact_open', lang), 'url': admin_url}]]}
        self._send_to_admin_group(text, profile=sender, event_type='contact', reply_markup=button, site=site)

    def log_service_feedback(self, feedback) -> None:
        """New feedback from a My Services app (apptelemetry). The e-mail is never included."""
        lang = owner_lang()
        text = t(
            'adm.feedback_new', lang, icon=ce('contact_msg', '📩'),
            app=escape(feedback.app),
            rating=f'{feedback.rating}/5' if feedback.rating else '—',
            version=escape(feedback.app_version or '—'),
            body=escape(feedback.message[:500]),
        )
        try:
            from django.urls import reverse
            path = reverse('admin:apptelemetry_appfeedback_change', args=[feedback.pk])
        except Exception:
            admin_prefix = getattr(settings, 'ADMIN_URL_PREFIX', 'admin/').rstrip('/') + '/'
            path = f'/{admin_prefix}apptelemetry/appfeedback/{feedback.pk}/change/'
        button = {'inline_keyboard': [[{'text': t('adm.contact_open', lang), 'url': f'{self._domain}{path}'}]]}
        self._send_to_admin_group(text, profile=None, event_type='feedback', reply_markup=button)

    def log_service_bug_report(self, report) -> None:
        """A problem report from a My Services app: a short summary, then the device list and the diagnostic log as
        a file. No e-mail address reaches Telegram: the report's own is left out and any in the text or the log
        (the app logs the account's in account mode) is replaced with [hidden]; the admin page keeps the full report."""
        lang = owner_lang()
        devices = report.device_info if isinstance(report.device_info, dict) else {}
        text = t(
            'adm.bug_report_new', lang, icon=ce('bug_report', '🐞'),
            app=escape(report.app),
            version=escape(report.app_version or '—'),
            os=escape(report.os_version or '—'),
            mode=escape(report.connection_mode or '—'),
            mic=escape(_device_line(devices.get('mic'))),
            phones=escape(_device_line(devices.get('headphones'))),
            body=escape(_hide_emails(report.message[:500])),
        )
        try:
            from django.urls import reverse
            path = reverse('admin:apptelemetry_appbugreport_change', args=[report.pk])
        except Exception:
            admin_prefix = getattr(settings, 'ADMIN_URL_PREFIX', 'admin/').rstrip('/') + '/'
            path = f'/{admin_prefix}apptelemetry/appbugreport/{report.pk}/change/'
        button = {'inline_keyboard': [[{'text': t('adm.contact_open', lang), 'url': f'{self._domain}{path}'}]]}
        self._send_to_admin_group(text, profile=None, event_type='bug_report', reply_markup=button)

        group_id = SiteSettingsService.get().telegram_admin_group_id
        if not group_id or not (report.log or devices):
            return
        content = (
            f'{report.app} bug report #{report.pk}\n'
            f'version: {report.app_version or "-"}\nos: {report.os_version or "-"}\n'
            f'platform: {report.platform or "-"}\nconnection: {report.connection_mode or "-"}\n'
            f'ui language: {report.ui_language or "-"}\n\n'
            f'message:\n{report.message}\n\n'
            f'devices:\n{json.dumps(devices, ensure_ascii=False, indent=2)}\n\n'
            f'log:\n{report.log}\n'
        )
        content = _hide_emails(content)
        folder = tempfile.mkdtemp(prefix='bugreport-')
        try:
            file_path = os.path.join(folder, f'{report.app}-report-{report.pk}.txt')
            with open(file_path, 'w', encoding='utf-8') as fh:
                fh.write(content)
            self.api.send_document(group_id, file_path, caption=f'#{report.pk}')
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def log_livebridge(self, kind: str, **ids) -> None:
        """LiveBridge accounts need a person (apps/livebridge.alerts). Ids only — never e-mails or tokens."""
        lang = owner_lang()
        text = t(f'adm.lb_{kind}', lang, icon=ce('alert', '⚠️'), **{k: escape(str(v)) for k, v in ids.items()})
        button = None
        if 'account' in ids:
            from django.urls import reverse
            path = reverse('admin:livebridge_account_change', args=[ids['account']])
            button = {'inline_keyboard': [[{'text': t('adm.contact_open', lang), 'url': f'{self._domain}{path}'}]]}
        self._send_to_admin_group(text, profile=None, event_type='livebridge', reply_markup=button)

    # ── Private helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _admin_enabled(field_name: str) -> bool:
        """Check whether the admin-group toggle *field_name* is on."""
        site = SiteSettingsService.get()
        return getattr(site, field_name, True)

    @property
    def _domain(self) -> str:
        return getattr(settings, 'TELEGRAM_WEBHOOK_DOMAIN', DEFAULT_DOMAIN)

    def _admin_entity_url(self, profile) -> str:
        """Admin change page URL for a TelegramEntity."""
        try:
            from django.urls import reverse
            path = reverse(
                'admin:telegram_telegramentity_change',
                args=[profile.pk],
            )
            return f'{self._domain}{path}'
        except Exception:
            return self._domain

    def _tg_deep_link(self, startapp: str) -> str:
        """Build t.me Mini App deep link.

        Format: https://t.me/{bot_username}/{app_name}?startapp={param}
        Telegram bu linkni Mini App sifatida ochadi (in-app browser).
        """
        bot_username = getattr(settings, 'TELEGRAM_BOT_USERNAME', '')
        app_name = getattr(settings, 'TELEGRAM_WEBAPP_SHORT_NAME', '')
        if bot_username and app_name:
            return f'https://t.me/{bot_username}/{app_name}?startapp={startapp}'
        return ''

    def _send_to_admin_group(
        self,
        text: str,
        profile=None,
        event_type: str = '',
        reply_markup: Optional[dict] = None,
        photo_url: Optional[str] = None,
        site=None,
    ) -> Optional[int]:
        """Send message to admin group.  Saves AdminLogMessage for /ban lookup.

        *profile* is who triggered the event: a TelegramEntity, an
        interactions.identity.Actor (Telegram visitor or Google account) or None.
        """
        from interactions.identity import Actor
        from interactions.models import AdminLogMessage

        account = None
        if isinstance(profile, Actor):
            profile, account = profile.telegram, profile.account

        if site is None:
            site = SiteSettingsService.get()
        group_id = site.telegram_admin_group_id
        if not group_id:
            return None

        result = None
        if photo_url:
            result = self.api.send_photo(
                group_id, photo_url,
                caption=text, reply_markup=reply_markup,
            )
        if not result or not result.get('ok'):
            # Fallback to plain text (handles expired photo URLs, caption > 1024 chars, etc.)
            if photo_url:
                logger.info('send_photo failed, falling back to send_message')
            result = self.api.send_message(group_id, text, reply_markup=reply_markup)

        msg_data = result.get('result') if result else None
        if result and result.get('ok') and msg_data:
            msg_id = msg_data.get('message_id')
            if not msg_id:
                return None
            AdminLogMessage.objects.create(
                message_id=msg_id,
                profile=profile,
                account=account,
                event_type=event_type,
            )
            return msg_id
        return None

    def _should_notify(self, profile, pref_field: str, site=None) -> bool:
        """
        Check if *profile* should receive the given notification type.
        Site owner always receives, regardless of preferences.
        """
        from interactions.models import NotificationPreference

        if self._is_site_owner(profile, site=site):
            return True
        pref, _ = NotificationPreference.objects.get_or_create(profile=profile)
        return getattr(pref, pref_field, True)

    def _is_site_owner(self, profile, site=None) -> bool:
        if site is None:
            site = SiteSettingsService.get()
        owner_id = site.telegram_owner_id
        return bool(owner_id and profile.telegram_id == owner_id)

    def _comment_image_url(self, comment) -> Optional[str]:
        """Return absolute URL for the comment image, or None."""
        if not comment.image:
            return None
        return f'{self._domain}{comment.image.url}'

    def _deep_link_button(self, label: str, startapp: str, fallback_url: str = '', site=None) -> dict:
        """Build inline keyboard with Mini App deep link button.

        Button text should NOT contain emoji — icon_custom_emoji_id handles that.
        """
        deep_url = self._tg_deep_link(startapp) if startapp else ''
        url = deep_url or fallback_url or self._domain
        btn = {'text': label, 'url': url}
        # Add custom emoji icon for the button
        if site is None:
            site = SiteSettingsService.get()
        emoji_id = getattr(site, 'tg_emoji_comment', '') or ''
        if emoji_id:
            btn['icon_custom_emoji_id'] = emoji_id
        return {'inline_keyboard': [[btn]]}

    @staticmethod
    def _content_startapp(obj) -> str:
        """Build startapp parameter for a content object (Post/Project)."""
        model = obj.__class__.__name__.lower()
        slug = getattr(obj, 'slug', '')
        if model == 'post' and slug:
            return f'post-{slug}'
        if model == 'project' and slug:
            return f'proj-{slug}'
        return ''

    @staticmethod
    def _content_url(comment) -> str:
        """Resolve relative URL for the content object a comment is attached to."""
        obj = comment.content_object
        if hasattr(obj, 'get_absolute_url'):
            return obj.get_absolute_url()
        return '/'

    def _full_url(self, comment) -> str:
        """Full absolute URL for the content a comment belongs to."""
        return f'{self._domain}{self._content_url(comment)}'

    def _comment_anchor_url(self, comment) -> str:
        """Full URL pointing directly to a specific comment."""
        return f'{self._full_url(comment)}#comment-{comment.id}'

    @staticmethod
    def _content_title(content_object) -> str:
        return getattr(content_object, 'title', str(content_object))
