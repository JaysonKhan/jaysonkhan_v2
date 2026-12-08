"""
New mail in admin@jaysonkhan.com becomes a note in the Telegram admin group.

Why (owner, 2026-12-08): the mailbox sends no phone notifications, an invitation sat there unseen and the
call was missed. The Maildir files are read directly and read-only: no IMAP login, no change to Postfix,
Dovecot or Roundcube. A note carries the sender, the subject, the arrival time and, for an invitation, the
start of the event; never the text of the message.

`run()` is started by systemd (security/systemd/jaysonkhan-mailnotify.*) through `manage.py mail_notify`.
"""
from __future__ import annotations

import email
import hashlib
import json
import os
import re
import time
from collections import namedtuple
from datetime import datetime, timezone
from email.errors import HeaderParseError
from email.header import decode_header, make_header
from email.utils import parseaddr
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from core.bot_i18n import t

MAILBOX = 'admin@jaysonkhan.com'
MAILDIR = '/var/mail/vhosts/jaysonkhan.com/admin'
STATE_FILE = '/var/lib/jaysonkhan-mailnotify/state.json'
WEBMAIL_URL = 'https://mail.jaysonkhan.com/'
TASHKENT = ZoneInfo('Asia/Tashkent')

# One run announces at most this many mails, the rest wait for the next run: a spam burst to the forty
# aliases of this mailbox must not flood the group (Telegram allows about 20 messages a minute there).
PER_RUN = 10
# Headers and the calendar part sit at the top of a message; attachments are not read.
READ_LIMIT = 1 << 20
# Announced mails remembered by Message-ID: Dovecot gives a mail a new file name when it is moved to
# another folder and back (restored from Trash), and that must not look like new mail.
REMEMBERED = 500

# Cron and chkrootkit reports: root@$myorigin is routed into this mailbox (uzexam ops/mail/reliability.py).
SYSTEM_SENDER = 'root@jaysonkhan.com'
DMARC_SUBJECT = re.compile(r'\s*report domain:', re.I)             # RFC 7489, 7.2.1.1
INVITATION_SUBJECT = re.compile(r'\s*(updated\s+)?invitation:', re.I)
# Hiring platforms mail candidates through bulk senders that add List-Unsubscribe; a reply to a job
# application must not be silenced as a newsletter (two such mails in November 2026).
HIRING_DOMAINS = ('greenhouse-mail.io', 'greenhouse.io', 'lever.co', 'ashbyhq.com', 'workable.com',
                  'workablemail.com')
# The only link a note takes from a message. Anything else in X-GOOGLE-CONFERENCE would let a stranger
# put a button of their choice under the owner's finger.
MEET_URL = re.compile(r'https://meet\.google\.com/[A-Za-z0-9_\-/?=&]+')

TITLES = {'mail': 'mail.new', 'invite': 'mail.invite', 'update': 'mail.invite_updated',
          'cancel': 'mail.invite_cancelled'}

Note = namedtuple('Note', 'announce key text markup')
Result = namedtuple('Result', 'sent silent failed')


def unique_name(filename: str) -> str:
    """A Maildir file name without its flags (`:2,S`): those change when the mail is read."""
    return filename.split(':', 1)[0]


def _decoded(value) -> str:
    """A header value with RFC 2047 words decoded, on one line."""
    text = str(value or '')
    try:
        text = str(make_header(decode_header(text)))
    except (HeaderParseError, LookupError, UnicodeError):
        pass                                    # a broken or unknown encoding: show it as it was sent
    return ' '.join(text.split())


def _shortened(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip() + '…'


def _calendar(message) -> str | None:
    """The text of the message's `text/calendar` part, None when it has none."""
    for part in message.walk():
        if part.get_content_type() == 'text/calendar':
            payload = part.get_payload(decode=True) or b''
            try:
                return payload.decode(part.get_content_charset() or 'utf-8', 'replace')
            except LookupError:
                return payload.decode('utf-8', 'replace')
    return None


def _event(calendar: str) -> dict:
    """METHOD plus the first event's DTSTART and conference link, each as (parameters, value)."""
    found, inside = {}, False
    for line in re.sub(r'\r?\n[ \t]', '', calendar).splitlines():      # RFC 5545 line unfolding
        name, _, value = line.partition(':')
        key, _, parameters = name.partition(';')
        key, value = key.upper(), value.strip()
        if key == 'METHOD':
            found[key] = ('', value.upper())
        elif key == 'BEGIN' and value.upper() == 'VEVENT':
            inside = True                       # a VTIMEZONE block before it has DTSTART lines of its own
        elif key == 'END' and value.upper() == 'VEVENT':
            break
        elif inside and key in ('DTSTART', 'X-GOOGLE-CONFERENCE'):
            found.setdefault(key, (parameters, value))
    return found


def _zone(name: str):
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError):     # not an IANA name (Outlook sends Windows zone names)
        return None


def _starts(parameters: str, value: str, lang: str) -> str:
    """An event's DTSTART as text: Tashkent time when the zone is known, otherwise as it was sent."""
    stamp = re.fullmatch(r'(\d{8})(?:T(\d{6})(Z?))?', value)
    try:
        if not stamp:
            return ''
        if not stamp[2]:
            return datetime.strptime(stamp[1], '%Y%m%d').strftime('%d.%m.%Y')      # an all-day event
        local = datetime.strptime(stamp[1] + stamp[2], '%Y%m%d%H%M%S')
    except ValueError:
        return ''
    named = re.search(r'(?:^|;)TZID="?([^";]+)', parameters, re.I)
    zone = timezone.utc if stamp[3] else _zone(named[1]) if named else None
    if zone is None:
        return f'{local:%d.%m.%Y %H:%M}' + (f' ({named[1]})' if named else '')
    return f"{local.replace(tzinfo=zone).astimezone(TASHKENT):%d.%m.%Y %H:%M} ({t('mail.tashkent', lang)})"


def _kind(message, address: str, subject: str, calendar: str | None, method: str) -> str:
    """silent | mail | invite | update | cancel. The order of the rules is the policy."""
    if address == SYSTEM_SENDER:
        return 'silent'
    if DMARC_SUBJECT.match(subject) or 'dmarc' in address.partition('@')[0]:
        return 'silent'
    invited = INVITATION_SUBJECT.match(subject)
    if calendar is not None and method == 'CANCEL':
        return 'cancel'
    if invited and invited[1]:
        return 'update'
    if invited or (calendar is not None and method != 'REPLY'):
        return 'invite'                         # before the bulk rule: a missed invitation is why this exists
    domain = address.rpartition('@')[2]
    if any(domain == known or domain.endswith('.' + known) for known in HIRING_DOMAINS):
        return 'mail'
    if message.get('List-Unsubscribe') is not None or _decoded(message.get('Precedence')).lower() == 'bulk':
        return 'silent'
    return 'mail'


def compose(raw: bytes, arrived: datetime, lang: str) -> Note:
    """Decide whether one raw message is announced and build its note."""
    message = email.message_from_bytes(raw)
    name, address = parseaddr(str(message.get('From') or ''))
    name, address = _shortened(_decoded(name), 80), _shortened(address.strip().lower(), 120)
    subject = _decoded(message.get('Subject'))
    identity = str(message.get('Message-ID') or '').strip() or f"{address}|{message.get('Date')}|{subject}"
    key = hashlib.sha256(identity.encode('utf-8', 'replace')).hexdigest()[:32]

    calendar = _calendar(message)
    event = _event(calendar) if calendar is not None else {}
    kind = _kind(message, address, subject, calendar, event.get('METHOD', ('', ''))[1])
    if kind == 'silent':
        return Note(False, key, '', None)

    sender = f'{name} <{address}>' if name and address else address or name or '?'
    starts = _starts(*event['DTSTART'], lang) if 'DTSTART' in event else ''
    lines = [f'{t(TITLES[kind], lang)} · {MAILBOX}']
    if starts:
        lines.append(t('mail.starts', lang, when=escape(starts)))
    lines += [
        t('mail.from', lang, sender=escape(sender)),
        t('mail.subject', lang, subject=escape(_shortened(subject, 200)) or t('mail.no_subject', lang)),
        t('mail.received', lang, when=f"{arrived:%d.%m.%Y %H:%M} ({t('mail.tashkent', lang)})"),
    ]
    buttons = [[{'text': t('mail.open', lang), 'url': WEBMAIL_URL}]]
    meet = event.get('X-GOOGLE-CONFERENCE', ('', ''))[1]
    if kind != 'cancel' and MEET_URL.fullmatch(meet):
        buttons.append([{'text': t('mail.meet', lang), 'url': meet}])
    return Note(True, key, '\n'.join(lines), {'inline_keyboard': buttons})


def _inbox(maildir: Path) -> dict[str, Path]:
    """Every message file of the inbox (`new/` unread, `cur/` seen by a mail client) by its unique name."""
    found = {}
    for folder in ('new', 'cur'):
        with os.scandir(maildir / folder) as entries:
            found.update((unique_name(entry.name), Path(entry.path)) for entry in entries if entry.is_file())
    return found


def _save(state_path: Path, state: dict) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    draft = state_path.with_name(state_path.name + '.tmp')
    draft.write_text(json.dumps(state))
    os.replace(draft, state_path)


def run(maildir, state_path, send, *, lang: str = 'uz', dry_run: bool = False, now: float | None = None) -> Result:
    """Announce the inbox mails not announced yet, oldest first.

    `send(text, reply_markup)` returns the Bot API answer (None when Telegram could not be reached).
    The state file keeps: `since` (the first run; whatever arrived before it is never announced), `seen`
    (file names already handled and still in the inbox) and `announced` (recent Message-ID hashes).
    """
    maildir, state_path = Path(maildir), Path(state_path)
    inbox = _inbox(maildir)
    try:
        state = json.loads(state_path.read_text())
    except FileNotFoundError:
        if not dry_run:
            _save(state_path, {'since': time.time() if now is None else now, 'seen': sorted(inbox), 'announced': []})
        return Result(0, 0, 0)

    seen = set(state['seen']) & inbox.keys()
    announced = list(state['announced'])
    sent = silent = failed = 0
    fresh = []
    for name in inbox.keys() - seen:
        try:
            arrived = inbox[name].stat().st_mtime           # Dovecot keeps the arrival time as the file's mtime
        except FileNotFoundError:
            continue                                        # just moved new/ -> cur/: the next run finds it
        if arrived < state['since']:
            seen.add(name)                                  # an old mail moved back into the inbox
        else:
            fresh.append((arrived, name))
    try:
        for arrived, name in sorted(fresh)[:PER_RUN]:
            try:
                with open(inbox[name], 'rb') as file:
                    raw = file.read(READ_LIMIT)
            except FileNotFoundError:
                continue
            try:
                note = compose(raw, datetime.fromtimestamp(arrived, TASHKENT), lang)
            except Exception:  # noqa: BLE001 - mail is hostile input: one unreadable message must not block the rest
                seen.add(name)
                failed += 1
                continue
            if not note.announce or note.key in announced:
                seen.add(name)
                silent += 1
                continue
            if dry_run:
                sent += 1
                continue
            answer = send(note.text, note.markup)
            if answer and answer.get('ok'):
                sent += 1
            elif answer and answer.get('error_code') == 400:
                failed += 1                                 # Telegram will never take this text: report, do not retry
            else:
                failed += 1
                break                                       # Telegram is unreachable: this mail and the rest wait
            seen.add(name)
            announced.append(note.key)
    finally:
        if not dry_run:
            _save(state_path, {'since': state['since'], 'seen': sorted(seen), 'announced': announced[-REMEMBERED:]})
    return Result(sent, silent, failed)
