"""Signing in to the site: the page with both ways in, Google One Tap, the header, signing out."""
import json
from unittest import mock
from urllib.parse import quote

from core.models import SiteSettings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from livebridge.models import Account
from livebridge.session import SESSION_KEY as GOOGLE_SESSION_KEY
from telegram.models import TelegramEntity

CLIENT_ID = 'test-client.apps.googleusercontent.com'
GOOGLE_ON = override_settings(GOOGLE_OAUTH_CLIENT_ID=CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET='test-secret')
INFO = {'sub': 'g-77', 'email': 'private@example.com', 'name': 'Gulnora Karimova',
        'picture': 'https://lh3.googleusercontent.com/a/face'}


@override_settings(TELEGRAM_BOT_USERNAME='site_test_bot', GOOGLE_OAUTH_CLIENT_ID='', GOOGLE_OAUTH_CLIENT_SECRET='')
class SiteSignInTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        SiteSettings.load()

    def setUp(self):
        cache.clear()  # the failed-sign-in limit lives in the cache

    def sign_in_telegram(self):
        visitor = TelegramEntity.objects.create(telegram_id=901, first_name='Temur', last_name='Aliyev')
        session = self.client.session
        session['tg_profile_id'] = visitor.pk
        session.save()
        return visitor

    def one_tap(self, credential='id-token', info=INFO, **extra):
        with mock.patch('livebridge.google.verify_id_token', return_value=info) as verify:
            response = self.client.post(reverse('google_one_tap'), json.dumps({'credential': credential}),
                                        content_type='application/json', **extra)
        return response, verify

    # ── the page ────────────────────────────────────────────────────────────

    @GOOGLE_ON
    def test_the_page_offers_google_and_telegram_and_comes_back_to_next(self):
        html = self.client.get(reverse('sign_in'), {'next': '/uz/blog/a-post/#comments-section'}).content.decode()
        self.assertIn(reverse('livebridge_google_start') + '?next=%2Fuz%2Fblog%2Fa-post%2F%23comments-section', html)
        self.assertIn('id="signin-telegram"', html)
        self.assertIn('data-next="/uz/blog/a-post/#comments-section"', html)
        self.assertIn('noindex', html)

    def test_without_google_configured_only_telegram_is_offered(self):
        html = self.client.get(reverse('sign_in')).content.decode()
        self.assertNotIn(reverse('livebridge_google_start'), html)
        self.assertIn('id="signin-telegram"', html)

    @override_settings(TELEGRAM_BOT_USERNAME='')
    def test_unconfigured_sign_in_offers_services_instead_of_a_dead_button(self):
        for name in ('sign_in', 'account'):
            with self.subTest(name=name):
                response = self.client.get(reverse(name))
                self.assertContains(response, 'class="account-entry__hint" role="status"')
                self.assertContains(response, f'class="btn" href="{reverse("services")}"')
                self.assertNotContains(response, reverse('livebridge_google_start'))
                self.assertNotContains(response, 'id="signin-telegram"')
                if name == 'account':
                    self.assertContains(response, '<button type="button" class="btn" disabled>')

    @GOOGLE_ON
    def test_guest_account_uses_google_and_returns_to_the_account(self):
        url = reverse('account')
        response = self.client.get(url)
        self.assertContains(response, 'images/agents/mira')
        self.assertContains(response, reverse('livebridge_google_start') + '?next=' + quote(url, safe=''))
        self.assertNotContains(response, 'id="signin-telegram"')

    def test_a_foreign_next_falls_back_to_home_and_a_signed_in_visitor_is_sent_on(self):
        html = self.client.get(reverse('sign_in'), {'next': 'https://evil.example/'}).content.decode()
        self.assertIn(f'data-next="{reverse("home")}"', html)
        self.sign_in_telegram()
        self.assertRedirects(self.client.get(reverse('sign_in'), {'next': '/uz/team/'}), '/uz/team/',
                             fetch_redirect_response=False)

    # ── the header ──────────────────────────────────────────────────────────

    @GOOGLE_ON
    def test_a_guest_sees_sign_in_and_the_google_prompt_instead_of_the_hire_button(self):
        html = self.client.get(reverse('about')).content.decode()
        self.assertIn('id="sign-in-link"', html)
        self.assertIn(reverse('sign_in') + '?next=', html)
        self.assertIn('https://accounts.google.com/gsi/client', html)
        self.assertIn(f'client_id: "{CLIENT_ID}"', html)
        self.assertNotIn('id="user-chip"', html)

    def test_no_google_prompt_without_a_client_id(self):
        self.assertNotIn('accounts.google.com/gsi', self.client.get(reverse('about')).content.decode())

    @GOOGLE_ON
    def test_a_signed_in_visitor_sees_their_picture_and_first_name_and_no_prompt(self):
        self.one_tap()
        html = self.client.get(reverse('about')).content.decode()
        self.assertIn('id="user-chip"', html)
        self.assertIn('https://lh3.googleusercontent.com/a/face', html)
        self.assertIn('<span class="user-chip__name">Gulnora</span>', html)
        self.assertIn(reverse('account'), html)
        self.assertNotIn('id="sign-in-link"', html)
        self.assertNotIn('accounts.google.com/gsi', html)
        self.assertNotIn('private@example.com', html)

    def test_a_telegram_visitor_gets_the_initial_when_there_is_no_picture(self):
        self.sign_in_telegram()
        html = self.client.get(reverse('about')).content.decode()
        self.assertIn('<span class="user-chip__avatar" aria-hidden="true">T</span>', html)
        self.assertIn('<span class="user-chip__name">Temur</span>', html)
        self.assertNotIn(f'href="{reverse("account")}"', html)  # the account page is Google-only

    # ── One Tap ─────────────────────────────────────────────────────────────

    def test_one_tap_signs_the_visitor_in_with_a_verified_token(self):
        response, verify = self.one_tap()
        self.assertEqual((response.status_code, response.json()), (200, {'status': 'ok'}))
        verify.assert_called_once_with('id-token')
        account = Account.objects.get(google_sub='g-77')
        self.assertEqual(account.picture_url, INFO['picture'])
        self.assertEqual(self.client.session[GOOGLE_SESSION_KEY], account.pk)

    def test_one_tap_refuses_a_bad_token_a_missing_one_and_a_closed_account(self):
        refused, _ = self.one_tap(info=None)
        self.assertEqual(refused.status_code, 401)
        self.assertNotIn(GOOGLE_SESSION_KEY, self.client.session)
        missing = self.client.post(reverse('google_one_tap'), '{}', content_type='application/json')
        self.assertEqual(missing.status_code, 400)
        Account.objects.create(google_sub='g-77', email='private@example.com', is_active=False)
        closed, _ = self.one_tap()
        self.assertEqual(closed.status_code, 403)
        self.assertNotIn(GOOGLE_SESSION_KEY, self.client.session)

    @override_settings(ALLOWED_HOSTS=['testserver'])
    def test_one_tap_is_same_origin_and_post_only(self):
        self.assertEqual(self.client.get(reverse('google_one_tap')).status_code, 405)
        with mock.patch('interactions.views._ALLOWED_ORIGINS', frozenset({'http://testserver', 'https://testserver'})):
            cross, verify = self.one_tap(HTTP_ORIGIN='https://evil.example')
            self.assertEqual(cross.status_code, 403)
            verify.assert_not_called()
            same, _ = self.one_tap(HTTP_ORIGIN='http://testserver')
            self.assertEqual(same.status_code, 200)

    def test_one_tap_stops_after_too_many_failures(self):
        for _attempt in range(15):
            self.assertEqual(self.one_tap(info=None)[0].status_code, 401)
        blocked, verify = self.one_tap()
        self.assertEqual(blocked.status_code, 429)
        verify.assert_not_called()

    # ── signing out ─────────────────────────────────────────────────────────

    def test_sign_out_clears_both_identities_and_goes_back(self):
        self.sign_in_telegram()
        self.one_tap()
        response = self.client.post(reverse('sign_out'), {'next': '/uz/team/'})
        self.assertRedirects(response, '/uz/team/', fetch_redirect_response=False)
        self.assertNotIn('tg_profile_id', self.client.session)
        self.assertNotIn(GOOGLE_SESSION_KEY, self.client.session)
        self.assertEqual(self.client.get(reverse('sign_out')).status_code, 405)


class LanguageSwitchTest(TestCase):
    """The header's language switch: the current language, and one link to each of the others."""

    @classmethod
    def setUpTestData(cls):
        SiteSettings.load()

    def test_it_shows_the_current_language_and_links_the_other_three_once(self):
        import re
        html = self.client.get('/ru/about/').content.decode()
        self.assertEqual(html.count('id="lang-switch"'), 1)
        self.assertRegex(html, r'id="lang-current"[^>]*aria-expanded="false"[^>]*aria-label="Язык: RU"')
        links = re.findall(r'<a href="(/\w\w/about/)" class="lang-pill" data-lang-switch aria-label="([^"]+)"', html)
        self.assertEqual(links, [('/xo/about/', 'Xorazmcha'), ('/uz/about/', "O&#x27;zbekcha"), ('/en/about/', 'English')])
        self.assertNotIn('lang-switch--mobile', html)  # one switch for every screen size
