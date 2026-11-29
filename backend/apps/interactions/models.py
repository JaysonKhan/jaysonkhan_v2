from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Q
from telegram.models import TelegramEntity

# A row is written by exactly one identity: a Telegram visitor (`author`) or a Google account
# (`account`, livebridge.Account — the site's shared Google account). See interactions.identity.
GOOGLE_ACCOUNT = 'livebridge.Account'


def _one_identity(name, telegram_field='author'):
    return models.CheckConstraint(
        check=(Q(**{f'{telegram_field}__isnull': False, 'account__isnull': True})
               | Q(**{f'{telegram_field}__isnull': True, 'account__isnull': False})),
        name=name,
    )


def _actor_name(row, telegram_field='author') -> str:
    from .identity import Actor
    telegram = getattr(row, telegram_field)
    return Actor(telegram=telegram).display_name if telegram else Actor(account=row.account).display_name


class Comment(models.Model):
    """
    Generic comment that can be attached to any model (Post, Project, …).
    By default, comments are auto-approved (visible to all).
    Admin can mark them as reviewed via the 'is_reviewed' field.
    """
    author       = models.ForeignKey(
        TelegramEntity, on_delete=models.CASCADE, related_name='comments', null=True, blank=True,
    )
    account      = models.ForeignKey(
        GOOGLE_ACCOUNT, on_delete=models.CASCADE, related_name='comments', null=True, blank=True,
    )
    # Generic relation — works with Blog Post and Project
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id    = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')

    text         = models.TextField(max_length=1000, blank=True, default='')
    # Telegram-like features
    parent       = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='replies')
    image        = models.ImageField(upload_to='comments/images/', null=True, blank=True)
    reply_to = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='direct_replies')
    deleted_at = models.DateTimeField(null=True, blank=True)

    is_approved  = models.BooleanField(
        default=True,
        help_text='If False, the comment is hidden from users.'
    )
    is_reviewed  = models.BooleanField(
        default=False,
        help_text='Marked as True when an admin has seen/approved this comment manually.'
    )
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering            = ['created_at']
        verbose_name        = 'Comment'
        verbose_name_plural = 'Comments'
        indexes = [
            models.Index(fields=['content_type', 'object_id']),
        ]
        constraints = [_one_identity('comment_one_identity')]

    def __str__(self):
        return f"{_actor_name(self)}: {self.text[:50]}"


class CommentReaction(models.Model):
    """
    Store specific emoji reactions for individual comments.
    """
    comment = models.ForeignKey(Comment, on_delete=models.CASCADE, related_name='reactions')
    author  = models.ForeignKey(TelegramEntity, on_delete=models.CASCADE, null=True, blank=True)
    account = models.ForeignKey(GOOGLE_ACCOUNT, on_delete=models.CASCADE, null=True, blank=True)
    emoji   = models.CharField(max_length=20) # e.g. 👍, ❤, 🔥, 😂, 👎, 😱
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('comment', 'author')
        verbose_name = 'Comment Reaction'
        verbose_name_plural = 'Comment Reactions'
        constraints = [
            _one_identity('reaction_one_identity'),
            models.UniqueConstraint(fields=['comment', 'account'], condition=Q(account__isnull=False),
                                    name='reaction_once_per_account'),
        ]

    def __str__(self):
        return f"{_actor_name(self)} reacted {self.emoji} on {self.comment_id}"


class Like(models.Model):
    """
    Generic like (heart) — one per person (Telegram visitor or Google account) per object.
    """
    author       = models.ForeignKey(
        TelegramEntity, on_delete=models.CASCADE, related_name='likes', null=True, blank=True,
    )
    account      = models.ForeignKey(
        GOOGLE_ACCOUNT, on_delete=models.CASCADE, related_name='likes', null=True, blank=True,
    )
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id    = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')

    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together     = ('author', 'content_type', 'object_id')
        verbose_name        = 'Like'
        verbose_name_plural = 'Likes'
        indexes = [
            models.Index(fields=['content_type', 'object_id']),
        ]
        constraints = [
            _one_identity('like_one_identity'),
            models.UniqueConstraint(fields=['account', 'content_type', 'object_id'],
                                    condition=Q(account__isnull=False), name='like_once_per_account'),
        ]

    def __str__(self):
        return f"{_actor_name(self)} ❤ {self.content_type} #{self.object_id}"


# ── Notification & Moderation ────────────────────────────────────────────────

class NotificationPreference(models.Model):
    """
    Per-user toggle for notification types.
    Defaults to ON for all. Created lazily on first preference check.
    """
    profile = models.OneToOneField(
        TelegramEntity, on_delete=models.CASCADE,
        related_name='notification_pref',
    )
    replies_enabled = models.BooleanField(
        default=True,
        help_text='Receive notification when someone replies to your comment',
    )
    reactions_enabled = models.BooleanField(
        default=True,
        help_text='Receive notification when someone reacts to your comment',
    )

    class Meta:
        verbose_name = 'Notification Preference'
        verbose_name_plural = 'Notification Preferences'

    def __str__(self):
        return f"Prefs for {self.profile.display_name}"


class BotChatPref(models.Model):
    """
    Per-chat bot preferences keyed by raw Telegram chat id.

    Deliberately NOT tied to TelegramEntity: the bot must remember the
    language of anyone who talks to it (owner included), even if they never
    logged in on the site. Default language when no row exists is resolved
    from the Telegram client's language_code (see notifications.lang).
    """
    chat_id = models.BigIntegerField(unique=True)
    language = models.CharField(
        max_length=5, default='uz',
        help_text="Bot reply language for this chat ('uz' or 'ru')",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Bot Chat Preference'
        verbose_name_plural = 'Bot Chat Preferences'

    def __str__(self):
        return f"{self.chat_id}: {self.language}"


class UserBan(models.Model):
    """
    Tracks bans and mutes issued via the admin Telegram group.
    - ban  = permanent (expires_at is NULL)
    - mute = temporary (expires_at is set, auto-expired on check)
    """
    BAN = 'ban'
    MUTE = 'mute'
    BAN_TYPE_CHOICES = [
        (BAN, 'Permanent Ban'),
        (MUTE, 'Temporary Mute'),
    ]
    profile = models.ForeignKey(
        TelegramEntity, on_delete=models.CASCADE,
        related_name='bans', null=True, blank=True,
    )
    account = models.ForeignKey(
        GOOGLE_ACCOUNT, on_delete=models.CASCADE,
        related_name='bans', null=True, blank=True,
    )
    ban_type = models.CharField(max_length=10, choices=BAN_TYPE_CHOICES)
    reason = models.TextField(blank=True, default='')
    expires_at = models.DateTimeField(
        null=True, blank=True,
        help_text='Null = permanent ban. Set for temporary mutes.',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'User Ban'
        verbose_name_plural = 'User Bans'
        ordering = ['-created_at']
        indexes = [
            models.Index(
                fields=['profile', 'is_active'],
                name='ban_profile_active',
            ),
        ]
        constraints = [_one_identity('ban_one_identity', telegram_field='profile')]

    def __str__(self):
        status = 'active' if self.is_active else 'expired'
        return f"{self.get_ban_type_display()} — {_actor_name(self, 'profile')} ({status})"


class AdminLogMessage(models.Model):
    """
    Maps a Telegram message_id in the admin group to the user/event
    that triggered it. Used for /ban and /mute reply lookups.
    """
    EVENT_CHOICES = [
        ('comment', 'New Comment'),
        ('reply', 'Reply'),
        ('reaction', 'Reaction'),
        ('like', 'Like'),
        ('contact', 'Contact Form'),
        ('new_user', 'New User'),
    ]
    message_id = models.BigIntegerField(
        unique=True,
        help_text='Telegram message_id in the admin group',
    )
    profile = models.ForeignKey(
        TelegramEntity, on_delete=models.CASCADE,
        null=True, blank=True,
        related_name='admin_log_messages',
    )
    # Set instead of `profile` when a Google account triggered the event (so /ban and /mute find it).
    account = models.ForeignKey(
        GOOGLE_ACCOUNT, on_delete=models.CASCADE,
        null=True, blank=True,
        related_name='admin_log_messages',
    )
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Admin Log Message'
        verbose_name_plural = 'Admin Log Messages'

    def __str__(self):
        return f"Msg #{self.message_id} ({self.event_type})"


class ChannelShare(models.Model):
    """
    Records that a content object (Post / Project) was shared to a
    specific Telegram channel.  The unique_together constraint enforces
    one share per object per channel.
    """
    content_type = models.ForeignKey(
        ContentType, on_delete=models.CASCADE,
        related_name='channel_shares',
    )
    object_id = models.PositiveIntegerField()
    content_object = GenericForeignKey('content_type', 'object_id')

    channel_id = models.BigIntegerField(
        help_text='Telegram channel chat_id this was shared to',
    )
    telegram_message_id = models.BigIntegerField(
        null=True, blank=True,
        help_text='Message ID returned by Telegram after publishing',
    )
    shared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='channel_shares',
    )
    shared_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('content_type', 'object_id', 'channel_id')
        ordering = ['-shared_at']
        indexes = [
            models.Index(
                fields=['content_type', 'object_id'],
                name='cs_ct_oid',
            ),
        ]

    def __str__(self):
        return f'{self.content_type} #{self.object_id} → channel {self.channel_id}'
