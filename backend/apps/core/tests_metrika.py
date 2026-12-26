"""Check the public template with and without a configured Metrika counter."""
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from core.models import SiteSettings


class MetrikaTemplateTest(TestCase):
    def render_services(self, counter_id):
        self.addCleanup(cache.clear)
        site = SiteSettings.load()
        site.yandex_metrika_id = counter_id
        site.save(update_fields=["yandex_metrika_id"])
        return self.client.get(reverse("services"))

    def test_no_tracker_or_frame_handler_without_a_counter(self):
        self.assertNotContains(self.render_services(""), "mc.yandex.ru")

    def test_matching_guard_precedes_the_single_counter_and_keeps_the_pixel(self):
        response = self.render_services("12345678")
        match = "https://mc.yandex.ru/metrika/match.html"
        tag = "https://mc.yandex.ru/metrika/tag.js"
        self.assertContains(response, match, count=1)
        self.assertContains(response, tag, count=1)
        self.assertLess(response.content.index(match.encode()), response.content.index(tag.encode()))
        self.assertContains(response, 'ym(12345678, "init"', count=1)
        self.assertContains(response, "webvisor:true")
        self.assertContains(response, "https://mc.yandex.ru/watch/12345678", count=1)
