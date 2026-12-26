import re
from pathlib import Path

from django.test import SimpleTestCase

CONF = Path(__file__).resolve().parents[3] / "security/nginx/jaysonkhan.conf"


class MetrikaPolicyTest(SimpleTestCase):
    def test_only_public_pages_allow_the_metrika_socket(self):
        conf = CONF.read_text(encoding="utf-8")
        policies = re.findall(r'add_header Content-Security-Policy "([^"]+)" always;', conf)
        socket = "wss://mc.yandex.ru/solid.ws"
        public = []
        for policy in policies:
            rules = {key: values for key, *values in (r.split() for r in policy.split(";") if r.strip())}
            connections = rules["connect-src"]
            if "https://mc.yandex.ru" not in rules["script-src"]:
                self.assertNotIn(socket, connections)  # admin
                continue
            self.assertIn(socket, connections)
            self.assertNotIn("wss:", connections)
            self.assertNotIn("wss://mc.yandex.ru", connections)
            public.append("wss://jaysonkhan.com" in connections)
        self.assertCountEqual(public, [False, True])  # default and LiveVoice


class NginxTimeoutsTest(SimpleTestCase):
    def test_send_timeout_is_not_shorter_than_the_nginx_default(self):
        """A short send_timeout breaks pictures on slow phones: over HTTP/2 nginx resets the files that wait
        their turn (2026-12-02: with 10s, 12 of 20 files on one 35 KB/s connection arrived with 0 bytes)."""
        for seconds in re.findall(r"^\s*send_timeout\s+(\d+)s;", CONF.read_text(encoding="utf-8"), re.M):
            self.assertGreaterEqual(int(seconds), 60)
