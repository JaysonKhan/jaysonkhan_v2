from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from contact.models import ContactMessage
from core.dashboard import _traffic
from core.models import PageView
from livebridge.models import Account, LedgerEntry
from portfolio.models import TeamMember


@override_settings(ADMIN_ALLOWED_IPS=['127.0.0.1'])
class AdminUITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(
            username='owner', email='owner@example.com', is_staff=True, is_superuser=True,
        )

    def setUp(self):
        self.client.defaults['HTTP_X_REAL_IP'] = '127.0.0.1'

    def test_login_keeps_redirect_and_displays_errors(self):
        login = reverse('admin:login')
        target = reverse('admin:portfolio_project_changelist')
        response = self.client.get(login, {'next': target})
        self.assertContains(response, 'images/agents/sage')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(response, 'type="email" name="username"')
        self.assertContains(response, 'autocomplete="current-password"')
        self.assertContains(response, f'name="next" value="{target}"')
        response = self.client.post(login, {'username': 'unknown@example.com', 'password': 'invalid'})
        self.assertContains(response, 'role="alert"')
        self.assertContains(response, 'value="unknown@example.com"')
        self.assertNotContains(response, 'value="invalid"')

    def test_sidebar_hides_empty_badges_and_shows_unread_count(self):
        self.client.force_login(self.owner)
        url = reverse('admin:portfolio_project_changelist')
        self.assertNotContains(self.client.get(url), 'class="nav-count"')
        ContactMessage.objects.bulk_create([
            ContactMessage(name='Test', email='test@example.com', subject='Test', message='Test'),
        ])
        self.assertContains(self.client.get(url), '<span class="nav-count">1</span>')

    def test_editor_uses_public_portrait_and_keeps_clear_control(self):
        self.client.force_login(self.owner)
        member = TeamMember.objects.create(name='Sage', role='Review', photo='team/sage.png')
        response = self.client.get(reverse('admin:portfolio_teammember_change', args=[member.pk]))
        self.assertContains(response, f'src="{member.portrait_url}"')
        self.assertContains(response, 'name="photo-clear"')
        self.assertNotContains(response, '/media/team/sage.png')

    def test_owner_sees_only_current_counts_and_no_contact_details(self):
        self.client.force_login(self.owner)
        account = Account.objects.create(google_sub='one', email='private@example.com')
        Account.objects.create(google_sub='two', email='other@example.com', is_active=False)
        for kind in (LedgerEntry.PURCHASE, LedgerEntry.TRIAL, LedgerEntry.ADJUSTMENT):
            LedgerEntry.objects.create(account=account, kind=kind, reference=kind, units=1, balance_after=1)
        old = LedgerEntry.objects.create(
            account=account, kind=LedgerEntry.PURCHASE, reference='old', units=1, balance_after=1,
        )
        LedgerEntry.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=31))
        ContactMessage.objects.bulk_create([
            ContactMessage(name='Someone', email='sender@example.com', subject='Testing', message='Private body')
        ])
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, 'class="studio-row studio-activity"')
        self.assertContains(response, 'Testing')
        self.assertNotContains(response, 'private@example.com')
        self.assertNotContains(response, 'sender@example.com')
        self.assertNotContains(response, 'Private body')
        self.assertNotContains(response, '99.98%')
        self.assertNotContains(response, 'class="studio-chart"')
        panel = response.context['jk_dashboard']
        self.assertEqual([tile['value'] for tile in panel['tiles']], [0, 1, 1, 1])
        self.assertEqual(len(panel['groups']), 2)
        for tile in panel['tiles']:
            with self.subTest(url=tile['url']):
                listing = self.client.get(tile['url'])
                self.assertEqual(listing.status_code, 200)
                self.assertEqual(listing.context['cl'].result_count, tile['value'])

    def test_limited_staff_only_get_their_own_sections(self):
        staff = get_user_model().objects.create_user(username='staff', email='staff@example.com', is_staff=True)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label='portfolio', codename='view_project'))
        self.client.force_login(staff)
        response = self.client.get(reverse('admin:index'))
        panel = response.context['jk_dashboard']
        self.assertIsNone(panel['traffic'])
        self.assertFalse(panel['tiles'])
        self.assertEqual(len(panel['groups']), 1)
        links = panel['groups'][0]['links']
        self.assertEqual([link['url'] for link in links], [reverse('admin:portfolio_project_changelist')])
        self.assertNotContains(response, 'class="jk-grid jk-grid-4 studio-stats"')

    def test_chart_uses_local_midnight_and_all_known_sources(self):
        midnight = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        for i in range(7):
            visit = PageView.objects.create(source=f'source-{i}' if i < 6 else '')
            when = midnight + timedelta(minutes=1 if i < 2 else -1)
            PageView.objects.filter(pk=visit.pk).update(created_at=when)
        with self.assertNumQueries(3):
            traffic = _traffic(midnight + timedelta(hours=1))
        self.assertEqual(traffic['total'], 7)
        self.assertEqual([d['count'] for d in traffic['days']], [0] * 12 + [5, 2])
        self.assertEqual(traffic['days'][0]['height'], 0)
        self.assertEqual(len(traffic['sources']), 5)
        self.assertEqual(traffic['sources'][0]['pct'], 17)
