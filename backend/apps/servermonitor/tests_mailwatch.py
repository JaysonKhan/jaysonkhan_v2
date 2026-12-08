"""
New-mail notes for admin@jaysonkhan.com: which mail is announced, what the note carries, and that every
mail is announced exactly once. A real Maildir in a temp folder; Telegram is a recording fake.
"""
import io
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from core.models import SiteSettings
from core.services import SiteSettingsService
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from servermonitor import mailwatch

T0 = 1796636000                  # first run: 2026-12-07 09:33:20 UTC
ARRIVED = 1796722320             # 2026-12-08 09:32:00 UTC = 14:32 in Tashkent
WEBMAIL = 'https://mail.jaysonkhan.com/'

# Shaped like the Google Calendar invitation of 2026-12-07: the VTIMEZONE block carries its own DTSTART lines.
GOOGLE_ICS = '\r\n'.join([
    'BEGIN:VCALENDAR',
    'PRODID:-//Google Inc//Google Calendar 70.9054//EN',
    'VERSION:2.0',
    'CALSCALE:GREGORIAN',
    'METHOD:REQUEST',
    'BEGIN:VTIMEZONE',
    'TZID:Europe/London',
    'X-LIC-LOCATION:Europe/London',
    'BEGIN:DAYLIGHT',
    'TZOFFSETFROM:+0000',
    'TZOFFSETTO:+0100',
    'TZNAME:GMT+1',
    'DTSTART:19700329T010000',
    'RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU',
    'END:DAYLIGHT',
    'BEGIN:STANDARD',
    'TZOFFSETFROM:+0100',
    'TZOFFSETTO:+0000',
    'TZNAME:GMT',
    'DTSTART:19701025T020000',
    'RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU',
    'END:STANDARD',
    'END:VTIMEZONE',
    'BEGIN:VEVENT',
    'DTSTART;TZID=Europe/London:20261207T160000',
    'DTEND;TZID=Europe/London:20261207T163000',
    'DTSTAMP:20261207T094400Z',
    'ORGANIZER;CN=Sam Lee:mailto:sam@example.com',
    'UID:abc123@google.com',
    'X-GOOGLE-CONFERENCE:https://meet.google.com/abc-defg-hij',
    'DESCRIPTION:SECRET-EVENT-DESCRIPTION join with Google Meet: https://meet.g',
    ' oogle.com/abc-defg-hij',
    'SEQUENCE:0',
    'STATUS:CONFIRMED',
    'SUMMARY:Intro call',
    'BEGIN:VALARM',
    'ACTION:DISPLAY',
    'TRIGGER:-P0DT0H30M0S',
    'END:VALARM',
    'END:VEVENT',
    'END:VCALENDAR',
    '',
])


def ics(*event_lines, method='REQUEST'):
    return '\r\n'.join(['BEGIN:VCALENDAR', 'VERSION:2.0', f'METHOD:{method}', 'BEGIN:VEVENT',
                        *event_lines, 'SUMMARY:Call', 'END:VEVENT', 'END:VCALENDAR', ''])


def plain(*headers, body='SECRET-BODY-TEXT'):
    lines = [f'{name}: {value}' for name, value in headers]
    lines += ['MIME-Version: 1.0', 'Content-Type: text/plain; charset=UTF-8', '', body, '']
    return '\r\n'.join(lines).encode()


def invitation(*headers, calendar=GOOGLE_ICS, method='REQUEST'):
    lines = [f'{name}: {value}' for name, value in headers]
    lines += [
        'MIME-Version: 1.0',
        'Content-Type: multipart/alternative; boundary="b1"',
        '',
        '--b1',
        'Content-Type: text/plain; charset=UTF-8',
        '',
        'SECRET-BODY-TEXT',
        '--b1',
        f'Content-Type: text/calendar; charset=UTF-8; method={method}',
        'Content-Transfer-Encoding: 7bit',
        '',
        calendar,
        '--b1--',
        '',
    ]
    return '\r\n'.join(lines).encode()


FROM_ANNA = ('From', 'Anna Petrova <anna@example.com>')
FROM_SAM = ('From', 'Sam Lee <sam@example.com>')


class Telegram:
    """Records what would be sent; answers like the Bot API (queued `replies` first, then success)."""

    def __init__(self):
        self.sent = []
        self.replies = []

    def __call__(self, text, markup):
        self.sent.append((text, markup))
        if self.replies:
            return self.replies.pop(0)
        return {'ok': True, 'result': {'message_id': len(self.sent)}}

    @property
    def texts(self):
        return [text for text, _ in self.sent]

    def urls(self, index=-1):
        return [button['url'] for row in self.sent[index][1]['inline_keyboard'] for button in row]


class MaildirCase(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.maildir = Path(tmp.name) / 'admin'
        for sub in ('new', 'cur', 'tmp'):
            (self.maildir / sub).mkdir(parents=True)
        self.state = Path(tmp.name) / 'state' / 'state.json'
        self.telegram = Telegram()
        self.count = 0

    def deliver(self, raw, mtime=ARRIVED, sub='new'):
        """Write one message the way Dovecot does: a unique name, mtime = arrival time."""
        self.count += 1
        if b'Message-ID:' not in raw:
            raw = f'Message-ID: <m{self.count}@example.com>\r\n'.encode() + raw
        path = self.maildir / sub / f'{mtime}.M{self.count}P1.mail.jaysonkhan.com,S={len(raw)},W={len(raw) + 20}'
        path.write_bytes(raw)
        os.utime(path, (mtime, mtime))
        return path

    def run_watch(self, **kwargs):
        return mailwatch.run(self.maildir, self.state, self.telegram, **kwargs)

    def first_run(self):
        self.run_watch(now=T0)

    def note_for(self, raw):
        """The text of the note a freshly delivered message produces."""
        self.deliver(raw)
        before = len(self.telegram.sent)
        self.run_watch()
        self.assertEqual(len(self.telegram.sent), before + 1, 'expected exactly one note')
        return self.telegram.texts[-1]


class WhichMailIsAnnouncedTests(MaildirCase):
    def assert_silent(self, raw, mtime=ARRIVED):
        """`raw` produces no note, while an ordinary mail of the same run still does."""
        self.deliver(raw, mtime=mtime)
        self.deliver(plain(FROM_ANNA, ('Subject', 'Control mail')), mtime=ARRIVED + 1)
        self.run_watch()
        self.assertEqual(len(self.telegram.sent), 1)
        self.assertIn('Control mail', self.telegram.texts[0])

    def test_first_run_records_existing_mail_without_announcing_it(self):
        self.deliver(plain(FROM_ANNA, ('Subject', 'Old mail')), mtime=T0 - 86400, sub='cur')
        self.deliver(plain(FROM_ANNA, ('Subject', 'Unread old mail')), mtime=T0 - 60)

        self.run_watch(now=T0)

        self.assertEqual(self.telegram.sent, [])
        self.assertIn('Fresh mail', self.note_for(plain(FROM_ANNA, ('Subject', 'Fresh mail'))))

    def test_new_mail_is_announced_with_sender_subject_tashkent_time_and_webmail_link(self):
        self.first_run()

        text = self.note_for(plain(FROM_ANNA, ('Subject', 'Interview next week')))

        self.assertIn('Anna Petrova', text)
        self.assertIn('anna@example.com', text)
        self.assertIn('Interview next week', text)
        self.assertIn('08.12.2026 14:32', text)
        self.assertEqual(self.telegram.urls(), [WEBMAIL])

    def test_mail_is_announced_only_once(self):
        self.first_run()
        self.deliver(plain(FROM_ANNA, ('Subject', 'Hello')))

        first = self.run_watch()
        second = self.run_watch()

        self.assertEqual((first.sent, second.sent, len(self.telegram.sent)), (1, 0, 1))

    def test_dmarc_aggregate_report_is_silent(self):
        self.first_run()

        self.assert_silent(plain(('From', 'Postmaster <postmaster@reporter.example>'),
                                 ('Subject', 'Report Domain: jaysonkhan.com Submitter: google.com Report-ID: 1234')))

    def test_mail_from_a_dmarc_reporting_address_is_silent(self):
        self.first_run()

        self.assert_silent(plain(('From', 'noreply-dmarc-support@google.com'),
                                 ('Subject', 'Aggregate report for jaysonkhan.com')))

    def test_system_mail_from_root_is_silent(self):
        self.first_run()

        self.assert_silent(plain(('From', 'root <root@jaysonkhan.com>'), ('Subject', 'chkrootkit daily run')))

    def test_newsletter_with_list_unsubscribe_is_silent(self):
        self.first_run()

        self.assert_silent(plain(('From', 'GITEX <news@event.gitex.com>'), ('Subject', 'Last chance'),
                                 ('List-Unsubscribe', '<https://event.gitex.com/u/1>')))

    def test_precedence_bulk_is_silent(self):
        self.first_run()

        self.assert_silent(plain(('From', 'promo@shop.example'), ('Subject', 'Sale'), ('Precedence', 'bulk')))

    def test_hiring_platform_mail_is_announced_despite_list_unsubscribe(self):
        self.first_run()

        text = self.note_for(plain(('From', 'Acme Hiring <no-reply@eu.greenhouse-mail.io>'),
                                   ('Subject', 'Your application to Acme'),
                                   ('List-Unsubscribe', '<https://eu.greenhouse-mail.io/u/1>')))

        self.assertIn('Your application to Acme', text)

    def test_mail_that_was_in_the_mailbox_before_the_first_run_is_never_announced(self):
        self.first_run()

        self.assert_silent(plain(FROM_ANNA, ('Subject', 'Restored from Trash')), mtime=T0 - 86400)


class InvitationTests(MaildirCase):
    def setUp(self):
        super().setUp()
        self.first_run()

    def header(self, raw):
        return self.note_for(raw).splitlines()[0]

    def test_invitation_shows_the_event_start_in_tashkent_time(self):
        text = self.note_for(invitation(FROM_SAM, ('Subject', 'Invitation: Intro call @ Mon Dec 7, 2026 4pm')))

        self.assertIn('07.12.2026 21:00', text)     # 16:00 in London
        self.assertNotIn('1970', text)              # the VTIMEZONE block has DTSTART lines of its own

    def test_invitation_stands_out_from_ordinary_mail(self):
        ordinary = self.header(plain(FROM_ANNA, ('Subject', 'Hello')))
        invite = self.header(invitation(FROM_SAM, ('Subject', 'Invitation: Intro call')))

        self.assertNotEqual(invite, ordinary)

    def test_invitation_by_subject_alone_stands_out_the_same_way(self):
        with_calendar = self.header(invitation(FROM_SAM, ('Subject', 'Intro call')))
        by_subject = self.header(plain(FROM_SAM, ('Subject', 'Invitation: Intro call')))
        updated = self.header(plain(FROM_SAM, ('Subject', 'Updated invitation: Intro call')))
        ordinary = self.header(plain(FROM_SAM, ('Subject', 'Intro call')))

        self.assertEqual(by_subject, with_calendar)
        self.assertNotEqual(updated, ordinary)

    def test_invitation_is_announced_even_when_it_looks_like_bulk_mail(self):
        text = self.note_for(invitation(FROM_SAM, ('Subject', 'Invitation: Webinar'),
                                        ('List-Unsubscribe', '<https://example.com/u>'), ('Precedence', 'bulk')))

        self.assertIn('07.12.2026 21:00', text)

    def test_utc_event_start_is_converted(self):
        text = self.note_for(invitation(FROM_SAM, ('Subject', 'Call'), calendar=ics('DTSTART:20261209T110000Z')))

        self.assertIn('09.12.2026 16:00', text)

    def test_all_day_event_shows_the_date_without_a_time(self):
        text = self.note_for(invitation(FROM_SAM, ('Subject', 'Call'),
                                        calendar=ics('DTSTART;VALUE=DATE:20261209')))

        self.assertIn('09.12.2026', text)
        self.assertNotIn('09.12.2026 00:00', text)

    def test_unknown_time_zone_is_shown_as_sent_with_its_name(self):
        text = self.note_for(invitation(
            FROM_SAM, ('Subject', 'Call'), calendar=ics('DTSTART;TZID=Pacific Standard Time:20261209T090000')))

        self.assertIn('09.12.2026 09:00', text)
        self.assertIn('Pacific Standard Time', text)

    def test_cancelled_event_does_not_look_like_an_invitation(self):
        invite = self.header(invitation(FROM_SAM, ('Subject', 'Call')))
        cancelled = self.header(invitation(FROM_SAM, ('Subject', 'Canceled event: Call'),
                                           calendar=ics('DTSTART:20261209T110000Z', method='CANCEL'),
                                           method='CANCEL'))

        self.assertNotEqual(cancelled, invite)

    def test_cancelled_event_offers_no_link_to_join(self):
        self.note_for(invitation(FROM_SAM, ('Subject', 'Canceled event: Intro call'),
                                 calendar=GOOGLE_ICS.replace('METHOD:REQUEST', 'METHOD:CANCEL'), method='CANCEL'))

        self.assertEqual(self.telegram.urls(), [WEBMAIL])

    def test_answer_to_an_invitation_is_ordinary_mail(self):
        ordinary = self.header(plain(FROM_SAM, ('Subject', 'Accepted: Intro call')))
        answer = self.header(invitation(FROM_SAM, ('Subject', 'Accepted: Intro call'),
                                        calendar=ics('DTSTART:20261209T110000Z', method='REPLY'), method='REPLY'))

        self.assertEqual(answer, ordinary)

    def test_google_meet_link_becomes_a_button(self):
        self.note_for(invitation(FROM_SAM, ('Subject', 'Invitation: Intro call')))

        self.assertEqual(self.telegram.urls(), [WEBMAIL, 'https://meet.google.com/abc-defg-hij'])

    def test_conference_link_to_another_host_is_not_offered(self):
        self.note_for(invitation(FROM_SAM, ('Subject', 'Call'), calendar=ics(
            'DTSTART:20261209T110000Z', 'X-GOOGLE-CONFERENCE:https://meet.google.com.evil.example/abc')))

        self.assertEqual(self.telegram.urls(), [WEBMAIL])


class NoteContentTests(MaildirCase):
    def setUp(self):
        super().setUp()
        self.first_run()

    def test_note_never_carries_the_message_body_or_event_description(self):
        mail = self.note_for(plain(FROM_ANNA, ('Subject', 'Hello')))
        invite = self.note_for(invitation(FROM_SAM, ('Subject', 'Invitation: Intro call')))

        self.assertNotIn('SECRET', mail + invite)

    def test_sender_and_subject_are_escaped_for_telegram_html(self):
        text = self.note_for(plain(('From', '"R&D <Team>" <rd@example.com>'), ('Subject', '<b>Hi</b> & bye')))

        self.assertIn('&lt;b&gt;Hi&lt;/b&gt; &amp; bye', text)
        self.assertIn('R&amp;D &lt;Team&gt;', text)
        self.assertNotIn('<b>Hi</b>', text)

    def test_encoded_subject_is_decoded(self):
        text = self.note_for(plain(FROM_ANNA, ('Subject', '=?UTF-8?B?0J/RgNC40LLQtdGC?=')))

        self.assertIn('Привет', text)

    def test_very_long_subject_still_fits_one_telegram_message(self):
        text = self.note_for(plain(FROM_ANNA, ('Subject', 'word ' * 2000)))

        self.assertLess(len(text), 4096)

    def test_mail_without_subject_or_sender_name_is_still_announced(self):
        text = self.note_for(plain(('From', 'anna@example.com')))

        self.assertIn('anna@example.com', text)


class DeliveryOnceTests(MaildirCase):
    def setUp(self):
        super().setUp()
        self.first_run()

    def test_failed_send_is_retried_on_the_next_run(self):
        self.deliver(plain(FROM_ANNA, ('Subject', 'Important')))
        self.telegram.replies = [None]              # network error: the API wrapper returns None

        failed = self.run_watch()
        retried = self.run_watch()

        self.assertEqual((failed.sent, failed.failed), (0, 1))
        self.assertEqual((retried.sent, retried.failed), (1, 0))
        self.assertIn('Important', self.telegram.texts[-1])

    def test_message_telegram_rejects_is_reported_and_not_retried(self):
        self.deliver(plain(FROM_ANNA, ('Subject', 'Odd')))
        self.telegram.replies = [{'ok': False, 'error_code': 400, 'description': "Bad Request: can't parse entities"}]

        rejected = self.run_watch()
        again = self.run_watch()

        self.assertEqual(rejected.failed, 1)
        self.assertEqual((again.sent, again.failed, len(self.telegram.sent)), (0, 0, 1))

    def test_mail_after_a_failed_one_is_still_delivered_later(self):
        self.deliver(plain(FROM_ANNA, ('Subject', 'First')), mtime=ARRIVED)
        self.deliver(plain(FROM_ANNA, ('Subject', 'Second')), mtime=ARRIVED + 5)
        self.telegram.replies = [None]

        self.run_watch()
        self.run_watch()

        self.assertEqual([('First' in t, 'Second' in t) for t in self.telegram.texts[-2:]],
                         [(True, False), (False, True)])

    def test_message_that_cannot_be_read_is_reported_and_does_not_block_later_mail(self):
        self.deliver(plain(FROM_ANNA, ('Subject', 'Poison')), mtime=ARRIVED)
        self.deliver(plain(FROM_ANNA, ('Subject', 'After it')), mtime=ARRIVED + 5)
        real = mailwatch.compose

        def crash_on_first(raw, arrived, lang):
            if b'Poison' in raw:
                raise ValueError('parser bug')
            return real(raw, arrived, lang)

        with patch.object(mailwatch, 'compose', crash_on_first):
            first = self.run_watch()
            second = self.run_watch()

        self.assertEqual((first.sent, first.failed), (1, 1))
        self.assertEqual((second.sent, second.failed), (0, 0))
        self.assertIn('After it', self.telegram.texts[0])

    def test_subject_in_an_unknown_charset_is_still_announced(self):
        text = self.note_for(plain(FROM_ANNA, ('Subject', '=?x-no-such-charset?B?SGVsbG8=?= there')))

        self.assertIn('anna@example.com', text)
        self.assertIn('there', text)

    def test_opened_mail_moved_from_new_to_cur_is_not_announced_again(self):
        path = self.deliver(plain(FROM_ANNA, ('Subject', 'Hello')))
        self.run_watch()

        path.rename(self.maildir / 'cur' / path.name)
        self.run_watch()

        self.assertEqual(len(self.telegram.sent), 1)

    def test_maildir_flags_do_not_change_which_message_it_is(self):
        base = '1796712782.M977829P1694684.mail.jaysonkhan.com,S=122280,W=123887'

        self.assertEqual(mailwatch.unique_name(base + ':2,S'), base)
        self.assertEqual(mailwatch.unique_name(base + ':2,RS'), base)
        self.assertEqual(mailwatch.unique_name(base), base)

    def test_announced_mail_restored_under_a_new_file_name_is_not_announced_again(self):
        raw = plain(('Message-ID', '<same@example.com>'), FROM_ANNA, ('Subject', 'Hello'))
        first = self.deliver(raw)
        self.run_watch()                           # announced
        first.unlink()                             # moved to Trash...

        self.deliver(raw)                          # ...and restored: Dovecot gives the copy a new name
        self.run_watch()

        self.assertEqual(len(self.telegram.sent), 1)

    def test_burst_is_spread_over_runs_oldest_first(self):
        for n in range(12):
            self.deliver(plain(FROM_ANNA, ('Subject', f'Mail number {n:02d}')), mtime=ARRIVED + n)

        first = self.run_watch()
        second = self.run_watch()

        self.assertEqual((first.sent, second.sent), (10, 2))
        self.assertIn('Mail number 00', self.telegram.texts[0])
        self.assertIn('Mail number 11', self.telegram.texts[-1])

    def test_dry_run_sends_nothing_and_leaves_the_mail_for_a_real_run(self):
        self.deliver(plain(FROM_ANNA, ('Subject', 'Hello')))

        dry = self.run_watch(dry_run=True)
        real = self.run_watch()

        self.assertEqual((dry.sent, len(self.telegram.sent), real.sent), (1, 1, 1))


class FakeBotAPI:
    calls = []
    result = {'ok': True, 'result': {'message_id': 1}}

    def send_message(self, chat_id, text, **kwargs):
        FakeBotAPI.calls.append((chat_id, text, kwargs))
        return FakeBotAPI.result


class MailNotifyCommandTests(TestCase):
    GROUP = -1001234567890

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.maildir = Path(tmp.name) / 'admin'
        for sub in ('new', 'cur'):
            (self.maildir / sub).mkdir(parents=True)
        self.state = Path(tmp.name) / 'state.json'
        FakeBotAPI.calls = []
        FakeBotAPI.result = {'ok': True, 'result': {'message_id': 1}}
        patcher = patch('servermonitor.management.commands.mail_notify.TelegramBotAPI', FakeBotAPI)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(SiteSettingsService.invalidate)
        self.set_group(self.GROUP)

    def set_group(self, group_id):
        site = SiteSettings.load()
        site.telegram_admin_group_id = group_id
        site.save()

    def notify(self):
        out = io.StringIO()
        call_command('mail_notify', maildir=str(self.maildir), state=str(self.state), stdout=out)
        return out.getvalue()

    def deliver(self):
        raw = plain(('Message-ID', '<c1@example.com>'), FROM_ANNA, ('Subject', 'Interview next week'))
        path = self.maildir / 'new' / f'{ARRIVED}.M1P1.mail.jaysonkhan.com,S={len(raw)},W={len(raw) + 20}'
        path.write_bytes(raw)

    def test_note_goes_to_the_admin_group(self):
        self.notify()
        self.deliver()

        self.notify()

        (chat_id, text, kwargs), = FakeBotAPI.calls
        self.assertEqual(chat_id, self.GROUP)
        self.assertIn('Interview next week', text)
        self.assertEqual(kwargs['reply_markup']['inline_keyboard'][0][0]['url'], WEBMAIL)

    def test_run_log_carries_no_sender_or_subject(self):
        self.notify()
        self.deliver()

        out = self.notify()

        self.assertNotIn('anna@example.com', out)
        self.assertNotIn('Interview', out)

    def test_failed_send_fails_the_command(self):
        self.notify()
        self.deliver()
        FakeBotAPI.result = None

        with self.assertRaises(CommandError):
            self.notify()

    def test_missing_admin_group_fails_the_command_and_keeps_the_mail_pending(self):
        self.notify()
        self.deliver()
        self.set_group(None)

        with self.assertRaises(CommandError):
            self.notify()
        self.set_group(self.GROUP)
        self.notify()

        self.assertEqual(len(FakeBotAPI.calls), 1)


class NotifierIsWatchedTests(TestCase):
    def test_notifier_that_never_ran_is_reported_as_overdue(self):
        out = io.StringIO()

        call_command('cron_health_check', '--no-alert', stdout=out)

        self.assertIn('mail_notify', out.getvalue())
