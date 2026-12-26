"""The account pages: signed out / in, connecting the app with its code, history, devices, deletion."""
from unittest import mock
from urllib.parse import parse_qs, urlparse

from core.models import SiteSettings
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from livebridge import devices, wallet
from livebridge.models import Account, Device, DeviceGrant, LedgerEntry, Package
from livebridge.session import SESSION_KEY

LANGS = ('xo', 'uz', 'ru', 'en')
ENGLISH_ONLY = ('Sign in with Google', 'Connected — go back to the app')


def make_account(n=1):
    return Account.objects.create(google_sub=f'sub-{n}', email=f'person{n}@example.com')


def signed_in_client(account, **headers):
    client = Client(**headers)
    session = client.session
    session[SESSION_KEY] = account.pk
    session.save()
    return client


class AccountPagesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        SiteSettings.load()

    def setUp(self):
        cache.clear()
        self.enterContext(translation.override('en'))  # URLs under /en/, so the English copy is asserted
        self.account = make_account()
        self.client = signed_in_client(self.account)

    def connect_url(self, code=None):
        url = reverse('account_connect')
        return f'{url}?code={code}' if code else url

    def test_pages_render_in_every_language(self):
        for lang in LANGS:
            with self.subTest(lang=lang), translation.override(lang):
                grant, _ = devices.start_grant(f'device-{lang}-0001', f'Mac {lang}')
                pages = {
                    'signed out': Client().get(reverse('account')),
                    'signed in': self.client.get(reverse('account')),
                    'connect': self.client.get(self.connect_url(grant.user_code)),
                    'connected': self.client.post(reverse('account_connect'),
                                                  {'code': grant.user_code, 'action': 'connect'}),
                    'purchase done': self.client.get(reverse('account_purchase_done') + '?checkout_id=x'),
                }
                for name, response in pages.items():
                    self.assertEqual(response.status_code, 200, name)
                    html = response.content.decode()
                    self.assertIn('name="robots" content="noindex"', html, name)
                    self.assertIn(f'lang="{lang}"', html, name)
                    if lang != 'en':
                        for english in ENGLISH_ONLY:
                            self.assertNotIn(english, html, f'{name}: {english}')
                self.assertIn(grant.user_code, pages['connect'].content.decode())
                self.assertIn(f'Mac {lang}', pages['connect'].content.decode())
                if lang == 'en':
                    self.assertIn('Sign in with Google', pages['signed out'].content.decode())
                    self.assertIn('Connected — go back to the app', pages['connected'].content.decode())

    def test_connect_requires_sign_in_and_keeps_the_code(self):
        response = Client().get(self.connect_url('BCDF-GHJK'))
        self.assertEqual(response.status_code, 302)
        location = urlparse(response['Location'])
        self.assertEqual(location.path, reverse('livebridge_google_start'))
        next_url = parse_qs(location.query)['next'][0]
        self.assertEqual(urlparse(next_url).path, reverse('account_connect'))
        self.assertIn('?code=BCDF-GHJK', next_url)

    def test_connect_and_cancel(self):
        grant, _ = devices.start_grant('device-0001', 'Work Mac')
        response = self.client.post(reverse('account_connect'), {'code': grant.user_code, 'action': 'connect'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Connected — go back to the app')
        self.assertContains(response, '5 free minutes added')
        grant.refresh_from_db()
        self.assertEqual((grant.status, grant.account), (DeviceGrant.APPROVED, self.account))

        other, _ = devices.start_grant('device-0002', 'Home PC')
        response = self.client.post(reverse('account_connect'), {'code': other.user_code, 'action': 'cancel'})
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Connected — go back to the app')
        other.refresh_from_db()
        self.assertEqual(other.status, DeviceGrant.DENIED)

    def test_connect_without_or_with_a_wrong_code_shows_the_code_field(self):
        response = self.client.get(self.connect_url())
        self.assertContains(response, 'name="code"')
        response = self.client.get(self.connect_url('BCDF-GHJK'))
        self.assertContains(response, 'name="code"')
        self.assertContains(response, 'This code is not valid or has expired.')

    def test_daily_cap_outcome_is_explained(self):
        with self.settings(LIVEBRIDGE_TRIALS_PER_DAY=0):
            grant, _ = devices.start_grant('device-0001', 'Work Mac')
            response = self.client.post(reverse('account_connect'), {'code': grant.user_code, 'action': 'connect'})
        self.assertContains(response, 'Free minutes have run out for today')
        self.assertNotContains(response, 'free minutes added')

    def test_wrong_codes_are_limited(self):
        for _ in range(10):
            response = self.client.get(self.connect_url('BCDF-GHJK'))
            self.assertContains(response, 'This code is not valid or has expired.')
        grant, _ = devices.start_grant('device-0001', 'Work Mac')
        with mock.patch('livebridge.devices.find_pending_grant') as lookup:
            response = self.client.get(self.connect_url(grant.user_code))
            lookup.assert_not_called()
        self.assertContains(response, 'Too many wrong codes.')
        self.assertNotContains(response, 'Work Mac')
        response = self.client.post(reverse('account_connect'), {'code': grant.user_code, 'action': 'connect'})
        self.assertContains(response, 'Too many wrong codes.')
        grant.refresh_from_db()
        self.assertEqual(grant.status, DeviceGrant.PENDING)

    def test_wrong_codes_are_limited_per_address(self):
        headers = {'HTTP_X_REAL_IP': '203.0.113.9'}
        for n in range(2, 5):
            client = signed_in_client(make_account(n), **headers)
            for _ in range(10):
                client.get(self.connect_url('BCDF-GHJK'))
        response = signed_in_client(make_account(5), **headers).get(self.connect_url('BCDF-GHJK'))
        self.assertContains(response, 'Too many wrong codes.')

    def test_device_sign_out_only_for_own_devices(self):
        other = make_account(2)
        theirs = Device.objects.create(account=other, device_id='device-9999', name='Their Mac',
                                       refresh_hash='x' * 64, refresh_expires_at='2030-01-01T00:00Z')
        mine = Device.objects.create(account=self.account, device_id='device-0001', name='My Mac',
                                     refresh_hash='y' * 64, refresh_expires_at='2030-01-01T00:00Z')
        response = self.client.post(reverse('account_device_sign_out', args=[theirs.pk]))
        self.assertEqual(response.status_code, 404)
        theirs.refresh_from_db()
        self.assertIsNone(theirs.revoked_at)
        response = self.client.post(reverse('account_device_sign_out', args=[mine.pk]))
        self.assertEqual(response.status_code, 302)
        mine.refresh_from_db()
        self.assertIsNotNone(mine.revoked_at)
        self.assertEqual(self.client.get(reverse('account_device_sign_out', args=[mine.pk])).status_code, 405)

    def test_delete_request_revokes_and_signs_out(self):
        device = Device.objects.create(account=self.account, device_id='device-0001', name='My Mac',
                                       refresh_hash='y' * 64, refresh_expires_at='2030-01-01T00:00Z')
        self.client.post(reverse('account_delete'))
        self.account.refresh_from_db()
        self.assertIsNone(self.account.deletion_requested_at)
        self.assertIn(SESSION_KEY, self.client.session)

        response = self.client.post(reverse('account_delete'), {'confirm': 'on'}, follow=True)
        self.account.refresh_from_db()
        device.refresh_from_db()
        self.assertIsNotNone(self.account.deletion_requested_at)
        self.assertIsNotNone(device.revoked_at)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertContains(response, 'Your account will be deleted within 30 days.')

    def test_history_and_balance(self):
        wallet.grant_trial(self.account, 'device-0001')
        wallet.record_usage(self.account, 'sess', 1, 0, 0, 200)
        response = self.client.get(reverse('account'))
        self.assertContains(response, '≈ 4 min')
        self.assertContains(response, '29\xa0000')
        self.assertContains(response, 'Free trial')
        self.assertContains(response, 'person1@example.com')
        for code in ('Starter', 'Medium', 'Large'):
            self.assertContains(response, code)

    def test_offer_checkout_only_for_configured_active_packages(self):
        Package.objects.update(polar_product_id='')
        Package.objects.filter(code='starter').update(polar_product_id='preview')
        url = reverse('account')
        with override_settings(POLAR_ACCESS_TOKEN=''):
            response = self.client.get(url)
            self.assertContains(response, 'Payment is not available right now.')
            self.assertNotContains(response, reverse('account_buy', args=['starter']))
        with override_settings(POLAR_ACCESS_TOKEN='test'):
            response = self.client.get(url)
            self.assertContains(response, reverse('account_buy', args=['starter']))
            self.assertNotContains(response, reverse('account_buy', args=['medium']))
            self.assertNotContains(response, 'Payment is not available right now.')
            Package.objects.update(is_active=False)
            self.assertContains(self.client.get(url), 'Payment is not available right now.')

    def test_history_groups_usage_by_call(self):
        wallet.credit(self.account, 360_000, LedgerEntry.PURCHASE, 'ord_1')
        for seq in range(60):  # ten minutes of reports every 10 s
            wallet.record_usage(self.account, 'sess-a', seq, 1000, 1000, 0)
        for seq in range(3):
            wallet.record_usage(self.account, 'sess-b', seq, 1000, 1000, 0)
        html = self.client.get(reverse('account')).content.decode()
        self.assertEqual(html.count('data-lb-entry'), 3)
        self.assertIn('Purchase', html)
        self.assertIn('\u22120.2', html)  # 60 × 24 units

    def test_a_call_charged_nothing_does_not_look_like_a_credit(self):
        wallet.record_usage(self.account, 'sess-a', 1, 1000, 1000, 0)  # balance was already zero
        html = self.client.get(reverse('account')).content.decode()
        self.assertEqual(html.count('data-lb-entry'), 1)
        self.assertNotIn('+0.0', html)

    @override_settings(POLAR_ACCESS_TOKEN='test')
    def test_deletion_requested_account_cannot_buy_or_connect(self):
        Package.objects.filter(code='starter').update(polar_product_id='preview')
        self.account.deletion_requested_at = '2026-11-26T12:00Z'
        self.account.save()
        page = self.client.get(reverse('account')).content.decode()
        self.assertNotIn(reverse('account_buy', args=['starter']), page)
        with mock.patch('livebridge.polar._post') as post:
            response = self.client.get(reverse('account_buy', args=['starter']), follow=True)
            post.assert_not_called()
        self.assertContains(response, 'Your account will be deleted within 30 days.')
        grant, _ = devices.start_grant('device-0001', 'Work Mac')
        response = self.client.get(self.connect_url(grant.user_code))
        self.assertContains(response, 'Your account will be deleted within 30 days.')
        self.assertNotContains(response, 'name="action"')
        self.client.post(reverse('account_connect'), {'code': grant.user_code, 'action': 'connect'})
        grant.refresh_from_db()
        self.assertEqual(grant.status, DeviceGrant.PENDING)

    def test_delete_request_alerts_the_owner(self):
        with mock.patch('livebridge.alerts.owner_alert') as alert:
            self.client.post(reverse('account_delete'), {'confirm': 'on'})
        alert.assert_called_once_with('deletion_requested', account=self.account.pk)

    def test_livebridge_page_links_to_the_account(self):
        account_url = reverse('account')
        response = Client().get(reverse('services_livebridge'))
        self.assertContains(response, f'href="{account_url}"')
        self.assertContains(response, '>Sign in<')
        response = self.client.get(reverse('services_livebridge'))
        self.assertContains(response, 'Your account')

    def test_sign_out_keeps_the_page_reachable(self):
        response = self.client.post(reverse('account_sign_out'), follow=True)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertContains(response, 'Sign in with Google')


class LegalPagesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        SiteSettings.load()

    def test_the_privacy_policy_covers_google_sign_in_for_comments_and_carries_its_own_date(self):
        for lang in LANGS:
            with self.subTest(lang=lang), translation.override(lang):
                html = self.client.get(reverse('livebridge_privacy')).content.decode()
                self.assertIn('name and profile picture', html)
                self.assertIn('Comments and reactions on this website', html)
                self.assertIn('<time datetime="2026-11-29">2026-11-29</time>', html)
        with translation.override('en'):
            terms = self.client.get(reverse('livebridge_terms')).content.decode()
        self.assertIn('<time datetime="2026-11-28">2026-11-28</time>', terms)  # the other pages keep theirs


class SiteAccountPageTest(TestCase):
    """The account page belongs to the whole site; LiveBridge is one block on it."""

    @classmethod
    def setUpTestData(cls):
        SiteSettings.load()

    def setUp(self):
        self.enterContext(translation.override('en'))

    def test_a_guest_is_offered_one_account_for_the_whole_site(self):
        html = Client().get(reverse('account')).content.decode()
        self.assertIn('<title>Your account |', html)
        self.assertIn('One account for the whole site', html)
        self.assertNotIn('JK - LiveBridge account', html)
        self.assertNotIn('acct-service', html)  # no service block for a guest

    def test_signed_in_the_page_names_the_person_and_shows_livebridge_as_a_service_block(self):
        account = Account.objects.create(google_sub='sub-9', email='person9@example.com', name='Gulnora Karimova',
                                         picture_url='https://lh3.googleusercontent.com/a/face')
        html = signed_in_client(account).get(reverse('account')).content.decode()
        self.assertIn('Gulnora Karimova', html)
        self.assertIn('https://lh3.googleusercontent.com/a/face', html)
        self.assertIn('Signed in as person9@example.com', html)
        service = html.index('class="acct-service"')
        self.assertIn(f'href="{reverse("services_livebridge")}">JK - LiveBridge</a>', html[service:])
        self.assertLess(service, html.index('data-lb-balance'))  # its balance sits inside its block
        self.assertIn('my comments, balance and history will be deleted', html)

    def test_an_account_without_a_picture_gets_its_initial(self):
        account = Account.objects.create(google_sub='sub-10', email='zarina@example.com')
        html = signed_in_client(account).get(reverse('account')).content.decode()
        self.assertIn('<span class="acct-id__avatar" aria-hidden="true">Z</span>', html)
