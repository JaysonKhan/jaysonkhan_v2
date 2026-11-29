"""Who is acting in a discussion: a Telegram visitor or a Google account.

Both can comment, like and react. A row (Comment, Like, CommentReaction, UserBan) points at exactly
one of them: `author`/`profile` (telegram.TelegramEntity) or `account` (livebridge.Account, the site's
Google account). With both signed in, the Telegram identity acts — it is the one the bot can notify.
"""
from __future__ import annotations

from dataclasses import dataclass

from livebridge.models import Account
from livebridge.session import current_account
from telegram.models import TelegramEntity, clean_public_name

TG_SESSION_KEY = 'tg_profile_id'
_CACHE_ATTR = '_discussion_actor'


@dataclass(frozen=True)
class Actor:
    telegram: TelegramEntity | None = None
    account: Account | None = None

    @property
    def obj(self):
        return self.telegram or self.account

    @property
    def key(self) -> str:
        """Stable id of this identity across both kinds ('tg:5', 'g:3')."""
        return f'tg:{self.telegram.pk}' if self.telegram else f'g:{self.account.pk}'

    @property
    def fields(self) -> dict:
        """The model fields that say "this row is mine" (author for Telegram, account for Google)."""
        return {'author': self.telegram} if self.telegram else {'account': self.account}

    @property
    def ban_fields(self) -> dict:
        return {'profile': self.telegram} if self.telegram else {'account': self.account}

    @property
    def display_name(self) -> str:
        """The public name: cleaned and length-capped. A Google account never shows its e-mail."""
        if self.telegram:
            return self.telegram.safe_display_name
        return clean_public_name(self.account.name, fallback=f'User #{str(self.account.pk)[-4:]}')

    @property
    def first_name(self) -> str:
        return self.display_name.split(' ')[0]

    @property
    def initial(self) -> str:
        for ch in self.display_name.lstrip('@'):
            if ch.isalnum():
                return ch.upper()
        return 'U'

    @property
    def photo_url(self) -> str:
        return (self.telegram.photo_url if self.telegram else self.account.picture_url) or ''

    @property
    def created_at(self):
        return self.obj.created_at

    @property
    def log_id(self) -> str:
        """For server logs: the Telegram id, or the Google account's row id (never an e-mail)."""
        return f'tg:{self.telegram.telegram_id}' if self.telegram else f'google:{self.account.pk}'

    def lock(self) -> None:
        """Row-lock this identity inside a transaction, so its writes run one at a time."""
        type(self.obj).objects.select_for_update().get(pk=self.obj.pk)


def actor_of(row) -> Actor | None:
    """The identity behind a Comment, Like or CommentReaction."""
    if row.author_id:
        return Actor(telegram=row.author)
    if row.account_id:
        return Actor(account=row.account)
    return None


def actor_key_of(row) -> str | None:
    """`actor_of(row).key` without loading the related row."""
    if row.author_id:
        return f'tg:{row.author_id}'
    if row.account_id:
        return f'g:{row.account_id}'
    return None


def telegram_profile(request) -> TelegramEntity | None:
    profile_id = request.session.get(TG_SESSION_KEY)
    if not profile_id:
        return None
    profile = TelegramEntity.objects.filter(pk=profile_id).first()
    if profile is None:
        request.session.pop(TG_SESSION_KEY, None)
    return profile


def current_actor(request) -> Actor | None:
    """The signed-in identity of this request (looked up once per request)."""
    if not hasattr(request, _CACHE_ATTR):
        profile = telegram_profile(request)
        account = None if profile else current_account(request)
        actor = Actor(telegram=profile) if profile else Actor(account=account) if account else None
        setattr(request, _CACHE_ATTR, actor)
    return getattr(request, _CACHE_ATTR)


def forget_actor(request) -> None:
    """Call after signing someone in or out mid-request."""
    if hasattr(request, _CACHE_ATTR):
        delattr(request, _CACHE_ATTR)
