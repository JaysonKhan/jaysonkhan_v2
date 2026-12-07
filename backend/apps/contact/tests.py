from unittest.mock import patch

from contact.models import ContactMessage
from contact.services import ContactRepository, ContactService
from contact.spam_protection import is_valid_contact
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse


class ContactServiceTest(TestCase):
    @patch('contact.services.send_mail')
    def test_send_contact_message_saves_and_notifies_only_the_owner(self, mock_send_mail):
        service = ContactService(ContactRepository())
        message = service.send_contact_message(
            name='Alice',
            email='alice@example.com',
            subject='Hello',
            message='Need a mobile app quote',
        )

        self.assertEqual(ContactMessage.objects.count(), 1)
        self.assertEqual(message.email, 'alice@example.com')
        # 2026-12-07: no reply to the typed address — bots used it to mail their links to strangers.
        self.assertEqual(mock_send_mail.call_count, 1)
        self.assertNotIn('alice@example.com', mock_send_mail.call_args.kwargs['recipient_list'])


class ContactMultilineSubjectTest(TestCase):
    """A message that starts with a greeting and a blank line must still reach the owner's inbox."""

    def setUp(self):
        cache.clear()
        from core.services import SiteSettingsService
        site = SiteSettingsService.get()
        site.email = 'owner@example.com'
        site.save()

    def test_service_flattens_the_subject_header(self):
        from django.core import mail
        ContactService(ContactRepository()).send_contact_message(
            'Ann', 'ann@example.com', 'Hi,\r\n\r\nI would like a quote', 'Hi,\r\n\r\nI would like a quote')
        owner = [m for m in mail.outbox if m.to == ['owner@example.com']]
        self.assertEqual(len(owner), 1)
        self.assertEqual(owner[0].subject, '[Contact Form] Hi, I would like a quote')

    def test_form_derives_a_single_line_subject(self):
        response = self.client.post(reverse('contact'), {
            'name': 'Ann', 'email': 'ann@example.com', 'message': 'Hello,\n\nCan we talk about a project next week?'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ContactMessage.objects.get().subject, 'Hello, Can we talk about a project next week?')


class ContactApiPermissionsTest(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(
            username='apiadmin',
            email='apiadmin@example.com',
            password='secret123',
            is_staff=True,
            is_superuser=True,
        )

    def test_contact_create_is_public(self):
        response = self.client.post(
            '/api/contact/',
            {
                'name': 'Bob',
                'email': 'bob@example.com',
                'subject': 'Question',
                'message': 'How soon can we start?',
            },
        )
        self.assertEqual(response.status_code, 201)

    def test_contact_list_requires_admin_auth(self):
        anon_response = self.client.get('/api/contact/')
        self.assertIn(anon_response.status_code, (401, 403))

        # USERNAME_FIELD is email (custom User) — SimpleJWT expects it, not username
        token_response = self.client.post(
            '/api/token/',
            {'email': 'apiadmin@example.com', 'password': 'secret123'},
            content_type='application/json',
        )
        self.assertEqual(token_response.status_code, 200)
        access = token_response.json()['access']

        auth_response = self.client.get(
            '/api/contact/',
            HTTP_AUTHORIZATION=f'Bearer {access}',
        )
        self.assertEqual(auth_response.status_code, 200)


class ContactFormSpamTest(TestCase):
    """Regression cover for the 2026-06..08 bulk-spam wave (32 of 35 messages).

    Samples below are verbatim from what actually landed in production.
    """

    def setUp(self):
        # The per-IP rate limit is cache-backed and every test client request
        # shares one IP — without this, the 4th post in the class 429s.
        cache.clear()
        self.url = reverse('contact')

    def _post(self, **overrides):
        data = {'name': 'Alice', 'email': 'alice@example.com',
                'message': 'Need a mobile app quote'}
        data.update(overrides)
        return self.client.post(self.url, data)

    def test_valid_contact_accepts_email_and_telegram_handle(self):
        self.assertTrue(is_valid_contact('raximjonr105@gmail.com'))
        self.assertTrue(is_valid_contact('@murodillo17'))

    def test_valid_contact_rejects_bot_garbage(self):
        self.assertFalse(is_valid_contact('@xqhjtxbh a oxips'))
        self.assertFalse(is_valid_contact('not-an-email'))

    @patch('contact.services.send_mail')
    def test_real_enquiry_is_saved(self, mock_send_mail):
        response = self._post(email='@jumayev_2k',
                              message="bu platforma nechanchi yilgi ma'lumot")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ContactMessage.objects.count(), 1)
        self.assertEqual(mock_send_mail.call_count, 1)

    @patch('contact.services.send_mail')
    def test_garbage_contact_is_rejected_and_not_stored(self, mock_send_mail):
        self._post(email='@xqhjtxbh a oxips', message='Test, message - Thank you!')
        self.assertEqual(ContactMessage.objects.count(), 0)
        self.assertEqual(mock_send_mail.call_count, 0)

    @patch('contact.services.send_mail')
    def test_link_blast_is_dropped_silently(self, mock_send_mail):
        response = self._post(message=(
            'https://mega.nz/file/3m5GTSoR https://telegra.ph/confidental-report '
            'https://im.ge/i/QMKop8M read this'
        ))
        self.assertEqual(response.status_code, 200)
        # Bot must see the same success page a human gets — an error tells the
        # sender their payload was fingerprinted, so they retune it.
        self.assertTrue(response.context['success'])
        self.assertEqual(ContactMessage.objects.count(), 0)
        self.assertEqual(mock_send_mail.call_count, 0)

    @patch('contact.services.send_mail')
    def test_spam_phrase_is_dropped_silently(self, mock_send_mail):
        self._post(message='The $27,000,000 Jackpot Is a Whisper from Destiny')
        self.assertEqual(ContactMessage.objects.count(), 0)
        self.assertEqual(mock_send_mail.call_count, 0)

    @patch('contact.services.send_mail')
    def test_link_in_the_name_is_dropped_silently(self, mock_send_mail):
        # The 2026-12-03/06 wave: the same link in name, subject and message, a stranger's address as the contact.
        spam = '@sofia_moon texted you: https://share.google/xxxxxxxxxxxx'
        response = self._post(name=spam, email='stranger@gmail.com', message=spam)
        self.assertTrue(response.context['success'])
        self.assertEqual(ContactMessage.objects.count(), 0)
        self.assertEqual(mock_send_mail.call_count, 0)

    @patch('contact.services.send_mail')
    def test_link_in_the_name_is_dropped_by_the_api_too(self, mock_send_mail):
        response = self.client.post('/api/contact/', {
            'name': 'Sofia_line: Hey https://share.google/xxxxxxxxxxxx', 'email': 'stranger@gmail.com',
            'subject': 'Hey', 'message': 'Hey'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(ContactMessage.objects.count(), 0)
        self.assertEqual(mock_send_mail.call_count, 0)

    @patch('contact.services.send_mail')
    def test_honeypot_field_is_no_longer_named_website(self, mock_send_mail):
        # 'website' is now an ordinary ignored field; only 'referral_code' baits.
        self._post(website='http://bot.example')
        self.assertEqual(ContactMessage.objects.count(), 1)

        cache.clear()
        self._post(referral_code='http://bot.example')
        self.assertEqual(ContactMessage.objects.count(), 1)


class ContactSenderLinkTest(TestCase):
    """A message from a signed-in visitor stays tied to that identity, whatever name they typed."""

    def setUp(self):
        from core.models import SiteSettings
        from django.core.cache import cache
        SiteSettings.load()
        cache.clear()  # the per-address rate limit lives in the cache

    def send(self, client=None, **fields):
        from django.urls import reverse
        data = {'name': 'Someone Else', 'email': 'typed@example.com', 'message': 'Hello, I have a question about UzExam.'}
        return (client or self.client).post(reverse('contact'), {**data, **fields})

    def test_a_guest_message_has_no_sender(self):
        from contact.models import ContactMessage
        self.assertEqual(self.send().status_code, 200)
        message = ContactMessage.objects.get()
        self.assertIsNone(message.telegram)
        self.assertIsNone(message.account)

    def test_a_google_account_and_a_telegram_visitor_are_linked(self):
        from contact.models import ContactMessage
        from livebridge.models import Account
        from livebridge.session import SESSION_KEY
        from telegram.models import TelegramEntity

        account = Account.objects.create(google_sub='g-1', email='private@example.com', name='Gulnora Karimova')
        session = self.client.session
        session[SESSION_KEY] = account.pk
        session.save()
        page = self.client.get('/en/contact/').content.decode()
        self.assertIn('This message will be linked to your account: Gulnora Karimova', page)
        self.send()
        self.assertEqual(ContactMessage.objects.get().account, account)
        self.assertEqual(ContactMessage.objects.get().name, 'Someone Else')  # what they typed is kept as typed

        visitor = TelegramEntity.objects.create(telegram_id=4242, first_name='Temur', username='temur_dev')
        other = self.client_class()
        session = other.session
        session['tg_profile_id'] = visitor.pk
        session.save()
        self.send(other, message='A second, different message from Telegram.')
        self.assertEqual(ContactMessage.objects.order_by('-pk').first().telegram, visitor)

    def test_the_owner_note_names_the_account_without_its_email(self):
        from unittest import mock

        from contact.models import ContactMessage
        from interactions.notifications.service import NotificationService
        from livebridge.models import Account
        from telegram.models import TelegramEntity

        service = NotificationService()
        sent = {'ok': True, 'result': {'message_id': 77}}

        def note_for(**link):
            message = ContactMessage.objects.create(name='N', email='typed@example.com', subject='S', message='M', **link)
            with mock.patch('interactions.notifications.service.SiteSettingsService.get') as site, \
                    mock.patch.object(service.api, 'send_message', return_value=sent) as send, \
                    mock.patch('interactions.models.AdminLogMessage.objects.create'):
                site.return_value = mock.Mock(telegram_admin_group_id=-100, admin_notify_contacts=True)
                service.log_contact_message(message)
            return send.call_args.args[1]

        account = Account.objects.create(google_sub='g-2', email='private@example.com', name='Gulnora Karimova')
        google_note = note_for(account=account)
        self.assertIn(f'Gulnora Karimova · Google #{account.pk}', google_note)
        self.assertNotIn('private@example.com', google_note)

        visitor = TelegramEntity.objects.create(telegram_id=4242, first_name='Temur', username='temur_dev')
        self.assertIn('Temur @temur_dev · Telegram <code>4242</code>', note_for(telegram=visitor))
        self.assertNotIn('Hisob', note_for())  # a guest: no account line
