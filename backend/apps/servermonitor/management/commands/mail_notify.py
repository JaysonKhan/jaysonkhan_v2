"""
Announce new mail of admin@jaysonkhan.com in the Telegram admin group (rules: servermonitor/mailwatch.py).

Started by systemd, not by the crontab, because the mailbox belongs to `vmail` and the unit grants the one
right needed to read it: `jaysonkhan-mailnotify.path` (a file appears in the mailbox) and
`jaysonkhan-mailnotify.timer` (every 5 minutes: retries a failed send, finds mail that arrived during a
run). Both go through `cron_run`, so a failed or missing run reaches the owner through `cron_health_check`.

Prints counts only: `cron_run` stores the output in the database, and mail senders and subjects do not
belong there.

Usage:
    python manage.py mail_notify
    python manage.py mail_notify --dry-run      # count what would be announced; send and record nothing
"""
from __future__ import annotations

from core.services import SiteSettingsService
from django.core.management.base import BaseCommand, CommandError
from interactions.notifications.lang import owner_lang
from interactions.notifications.telegram_api import TelegramBotAPI
from servermonitor import mailwatch


class Command(BaseCommand):
    help = 'Announce new mail of admin@jaysonkhan.com in the Telegram admin group.'

    def add_arguments(self, parser):
        parser.add_argument('--maildir', default=mailwatch.MAILDIR)
        parser.add_argument('--state', default=mailwatch.STATE_FILE)
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **options):
        group_id = SiteSettingsService.get().telegram_admin_group_id
        if not group_id:
            raise CommandError('telegram_admin_group_id not set in SiteSettings')
        api = TelegramBotAPI()
        result = mailwatch.run(
            options['maildir'], options['state'],
            lambda text, markup: api.send_message(group_id, text, reply_markup=markup),
            lang=owner_lang(), dry_run=options['dry_run'],
        )
        self.stdout.write(f'sent={result.sent} silent={result.silent} failed={result.failed}')
        if result.failed:
            raise CommandError(f'{result.failed} mail note(s) not delivered')
