"""
Ban / mute verification utility.

Kept separate for reusability — can be imported by views, middleware, etc.
"""
from __future__ import annotations

from typing import Optional

from django.utils import timezone


class BanCheckResult:
    """Immutable result of checking a user's ban status."""

    __slots__ = ('is_banned', 'ban_type', 'reason', 'expires_at')

    def __init__(
        self,
        is_banned: bool = False,
        ban_type: Optional[str] = None,
        reason: str = '',
        expires_at=None,
    ):
        self.is_banned = is_banned
        self.ban_type = ban_type
        self.reason = reason
        self.expires_at = expires_at

    @property
    def message(self) -> str:
        if not self.is_banned:
            return ''
        if self.ban_type == 'ban':  # UserBan.BAN
            return 'You have been permanently banned from commenting.'
        if self.expires_at:
            return (
                f'You are muted until '
                f'{timezone.localtime(self.expires_at).strftime("%Y-%m-%d %H:%M")} (Tashkent).'
            )
        return 'You are currently banned from commenting.'


def check_ban(actor) -> BanCheckResult:
    """
    Check whether *actor* (interactions.identity.Actor: a Telegram visitor or a
    Google account) is currently banned or muted.

    Expired mutes are auto-deactivated on every check so that
    subsequent requests don't need a cron job.
    """
    from interactions.models import UserBan  # avoid circular import

    now = timezone.now()

    # Fetch the most recent active ban/mute first; if none, skip the write path
    active = (
        UserBan.objects
        .filter(**actor.ban_fields, is_active=True)
        .order_by('-created_at')
        .first()
    )
    if not active:
        return BanCheckResult()

    # Auto-expire if this is a mute that has already passed its expiry
    if active.ban_type == UserBan.MUTE and active.expires_at and active.expires_at < now:
        active.is_active = False
        active.save(update_fields=['is_active'])
        return BanCheckResult()

    return BanCheckResult(
        is_banned=True,
        ban_type=active.ban_type,
        reason=active.reason,
        expires_at=active.expires_at,
    )
