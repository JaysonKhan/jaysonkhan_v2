from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from contact.models import ContactMessage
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
