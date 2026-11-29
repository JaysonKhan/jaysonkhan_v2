"""The Django side of LiveVoice (the voice agent): the page, its call token and the way to it."""

import json
import re

from core.models import SiteSettings
from demos.voice_agent.tokens import verify_token
from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

LANGS = ("xo", "uz", "ru", "en")


class VoiceAgentDemoPageTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        SiteSettings.load()

    def config(self, html: str) -> dict:
        match = re.search(r'<script id="voice-config" type="application/json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(match, "voice-config JSON is missing")
        return json.loads(match.group(1))

    def test_page_renders_in_every_language_with_a_valid_call_token(self):
        for lang in LANGS:
            with self.subTest(lang=lang), translation.override(lang):
                response = self.client.get(reverse("services_livevoice"))
                self.assertEqual(response.status_code, 200)
                config = self.config(response.content.decode())
                self.assertTrue(verify_token(settings.SECRET_KEY, config["token"]))
                self.assertIn("voice-agent-worklets", config["workletUrl"])
                self.assertEqual(set(config["text"]["errors"]), {
                    "mic_blocked", "closed", "bad_token", "busy", "ip_daily", "daily_budget", "time_up", "unavailable",
                })

    def test_strings_are_translated(self):
        with translation.override("ru"):
            html = self.client.get(reverse("services_livevoice")).content.decode()
        self.assertIn("Начать звонок", html)
        self.assertEqual(self.config(html)["text"]["listening"], "Слушает")
        self.assertIn("Из них 400 мс детектор реплики", html)  # the pause comes from VOICE_VAD_SILENCE_MS

    def test_it_is_listed_under_my_services_and_the_demo_menu_is_gone(self):
        with translation.override("en"):
            page_url = reverse("services_livevoice")
            services = self.client.get(reverse("services")).content.decode()
            about = self.client.get(reverse("about")).content.decode()
        self.assertEqual(page_url, "/en/services/livevoice/")
        self.assertIn(f'href="{page_url}"', services)
        self.assertNotIn(page_url, about)  # no menu entry of its own: it lives under My Services
        self.assertNotIn("/demos/", about)

    def test_the_old_demo_address_redirects_for_good(self):
        response = self.client.get("/ru/demos/voice-agent/")
        self.assertRedirects(response, "/ru/services/livevoice/", status_code=301)

    def test_only_the_demo_page_may_use_the_microphone(self):
        with translation.override("en"):
            demo = self.client.get(reverse("services_livevoice"))
            about = self.client.get(reverse("about"))
        self.assertIn("microphone=(self)", demo["Permissions-Policy"])
        self.assertIn("microphone=()", about["Permissions-Policy"])
