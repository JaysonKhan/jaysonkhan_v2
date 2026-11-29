"""A Google account (the site's shared account, livebridge.Account) in the discussion:
it comments, likes and reacts like a Telegram visitor, and can be banned like one."""
import json
from datetime import timedelta
from unittest import mock

from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from interactions.identity import Actor
from interactions.models import AdminLogMessage, Comment, CommentReaction, Like, UserBan
from interactions.notifications.ban_check import check_ban
from interactions.notifications.service import NotificationService
from livebridge.models import Account
from livebridge.session import SESSION_KEY as GOOGLE_SESSION_KEY
from portfolio.models import Project
from telegram.models import TelegramEntity


class GoogleCommenterTest(TestCase):
    def setUp(self):
        self.project = Project.objects.create(title='P', slug='p', description_rich='d', is_visible=True)
        self.ct = ContentType.objects.get_for_model(self.project)
        self.account = Account.objects.create(
            google_sub='g-1', email='private@example.com', name='Gulnora Karimova',
            picture_url='https://lh3.googleusercontent.com/a/face')
        self.telegram = TelegramEntity.objects.create(telegram_id=501, first_name='Temur')
        self.target = ('portfolio', 'project', self.project.pk)

    def sign_in_google(self, client=None):
        client = client or self.client
        session = client.session
        session[GOOGLE_SESSION_KEY] = self.account.pk
        session.save()

    def sign_in_telegram(self, client=None):
        client = client or self.client
        session = client.session
        session['tg_profile_id'] = self.telegram.pk
        session.save()

    def post_comment(self, text='Hello from Google', **extra):
        return self.client.post(reverse('interactions:add_comment', args=self.target), {'text': text, **extra})

    def test_a_google_account_posts_a_comment_under_its_name_and_picture(self):
        self.sign_in_google()
        response = self.post_comment()
        self.assertEqual(response.status_code, 201)
        comment = Comment.objects.get()
        self.assertEqual((comment.account, comment.author), (self.account, None))
        author = response.json()['comment']['author']
        self.assertEqual(author['display_name'], 'Gulnora Karimova')
        self.assertEqual(author['photo_url'], 'https://lh3.googleusercontent.com/a/face')
        self.assertEqual(author['initial'], 'G')
        self.assertTrue(response.json()['comment']['is_own'])
        self.assertNotIn('private@example.com', response.content.decode())

    def test_the_page_offers_the_composer_and_never_shows_the_email(self):
        self.sign_in_google()
        self.post_comment()
        html = self.client.get(reverse('project_detail', args=['p'])).content.decode()
        self.assertIn('id="discussion-form"', html)
        self.assertNotIn('id="discussion-login"', html)
        self.assertIn('Gulnora Karimova', html)
        self.assertNotIn('private@example.com', html)

    def test_a_guest_is_offered_both_ways_in(self):
        with self.settings(GOOGLE_OAUTH_CLIENT_ID='client-id'):
            html = self.client.get(reverse('project_detail', args=['p'])).content.decode()
        self.assertIn('id="discussion-widget"', html)
        self.assertIn(reverse('livebridge_google_start'), html)
        self.assertEqual(self.post_comment().status_code, 401)

    def test_own_comment_is_marked_only_for_its_author(self):
        Comment.objects.create(account=self.account, content_type=self.ct, object_id=self.project.pk, text='mine')
        listing = reverse('interactions:list_comments') + f'?app_label=portfolio&model=project&object_id={self.project.pk}'
        self.assertFalse(self.client.get(listing).json()['comments'][0]['is_own'])  # a guest
        self.sign_in_telegram()
        self.assertFalse(self.client.get(listing).json()['comments'][0]['is_own'])  # someone else
        other = self.client_class()
        self.sign_in_google(other)
        self.assertTrue(other.get(listing).json()['comments'][0]['is_own'])

    def test_likes_and_reactions_are_one_per_account(self):
        comment = Comment.objects.create(author=self.telegram, content_type=self.ct, object_id=self.project.pk, text='hi')
        self.sign_in_google()
        like_url = reverse('interactions:toggle_like', args=self.target)
        self.assertEqual(self.client.post(like_url).json(), {'liked': True, 'count': 1})
        self.assertEqual(Like.objects.get().account, self.account)
        self.assertEqual(self.client.post(like_url).json(), {'liked': False, 'count': 0})

        react_url = reverse('interactions:toggle_comment_reaction', args=[comment.pk])
        first = self.client.post(react_url, json.dumps({'emoji': '🔥'}), content_type='application/json').json()
        self.assertEqual((first['action'], first['reactions']), ('added', {'🔥': 1}))
        changed = self.client.post(react_url, json.dumps({'emoji': '👍'}), content_type='application/json').json()
        self.assertEqual((changed['action'], changed['reactions']), ('updated', {'👍': 1}))
        self.assertEqual(CommentReaction.objects.count(), 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CommentReaction.objects.create(account=self.account, comment=comment, emoji='🔥')

    def test_a_telegram_visitor_can_reply_to_a_google_comment_and_the_reverse(self):
        # not a first-day account: those may post only once in ten minutes
        Account.objects.filter(pk=self.account.pk).update(created_at=timezone.now() - timedelta(days=2))
        root = Comment.objects.create(account=self.account, content_type=self.ct, object_id=self.project.pk, text='root')
        self.sign_in_telegram()
        reply = self.post_comment('a reply here', parent_id=root.pk).json()['comment']
        self.assertEqual(reply['reply_to'], {'id': root.pk, 'name': 'Gulnora Karimova'})

        other = self.client_class()
        self.sign_in_google(other)
        back = other.post(reverse('interactions:add_comment', args=self.target),
                          {'text': 'and back again', 'parent_id': reply['id']}).json()['comment']
        self.assertEqual(back['reply_to']['name'], 'Temur')

    def test_only_the_author_account_can_delete_its_comment(self):
        comment = Comment.objects.create(account=self.account, content_type=self.ct, object_id=self.project.pk, text='mine')
        url = reverse('interactions:delete_comment', args=[comment.pk])
        self.sign_in_telegram()
        self.assertEqual(self.client.post(url).status_code, 404)
        owner = self.client_class()
        self.sign_in_google(owner)
        self.assertEqual(owner.post(url).status_code, 200)
        comment.refresh_from_db()
        self.assertIsNotNone(comment.deleted_at)

    def test_with_both_signed_in_the_telegram_identity_acts(self):
        self.sign_in_google()
        self.sign_in_telegram()
        self.post_comment()
        self.assertEqual(Comment.objects.get().author, self.telegram)

    def test_a_row_belongs_to_exactly_one_identity(self):
        common = {'content_type': self.ct, 'object_id': self.project.pk, 'text': 'x'}
        with self.assertRaises(IntegrityError), transaction.atomic():
            Comment.objects.create(**common)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Comment.objects.create(author=self.telegram, account=self.account, **common)

    def test_a_banned_account_cannot_comment_and_the_ban_is_its_own(self):
        UserBan.objects.create(account=self.account, ban_type=UserBan.BAN)
        self.assertTrue(check_ban(Actor(account=self.account)).is_banned)
        self.assertFalse(check_ban(Actor(telegram=self.telegram)).is_banned)
        self.sign_in_google()
        self.assertEqual(self.post_comment().status_code, 403)

    def test_the_admin_note_names_the_account_without_its_email_and_can_be_banned_from(self):
        comment = Comment.objects.create(account=self.account, content_type=self.ct, object_id=self.project.pk, text='hello')
        service = NotificationService()
        sent = {'ok': True, 'result': {'message_id': 9001}}
        with mock.patch('interactions.notifications.service.SiteSettingsService.get') as site, \
                mock.patch.object(service.api, 'send_message', return_value=sent) as send:
            site.return_value = mock.Mock(telegram_admin_group_id=-100, admin_notify_comments=True,
                                          telegram_webapp_name='', og_url='https://jaysonkhan.com')
            service.log_new_comment(comment)
        text = send.call_args.args[1]
        self.assertIn('Gulnora Karimova', text)
        self.assertNotIn('private@example.com', text)
        log = AdminLogMessage.objects.get(message_id=9001)
        self.assertEqual((log.account, log.profile), (self.account, None))
