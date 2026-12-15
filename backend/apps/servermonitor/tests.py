"""
Tests for the v2 owner-bot surface: /ip handlers (with a fake Telegram API),
control-panel command wiring, and the new formatters. No network, no systemd.
"""
import os
import tempfile
from unittest.mock import patch

from core import allowed_ips
from core.allowed_ips import add_ip, encode_ip, load_data
from django.test import TestCase, override_settings
from servermonitor.formatters import (
    format_db_report,
    format_error_scan,
    format_ssl_checks,
    format_web_checks,
)
from servermonitor.handlers import (
    _RESTARTABLE_UNITS,
    SERVER_COMMANDS,
    handle_server_callback,
)
from servermonitor.ip_handlers import (
    handle_ip_command,
    handle_start_payload,
    maybe_offer_ip_add,
)
from servermonitor.metrics import MONITORED_SERVICES
from servermonitor.web_checks import ErrorScan, HttpCheck, SslCheck


class FakeAPI:
    """Captures outgoing Telegram calls instead of hitting the network."""

    def __init__(self):
        self.sent = []
        self.answered = []
        self.edited = []
        self.actions = []
        self.posts = []

    def _post(self, method, data):
        self.posts.append((method, data))
        return {'ok': True, 'result': {}}

    def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text, kwargs))
        return {'ok': True, 'result': {'message_id': len(self.sent)}}

    def answer_callback_query(self, cb_id, text=''):
        self.answered.append((cb_id, text))
        return {'ok': True}

    def edit_message_text(self, **kwargs):
        self.edited.append(kwargs)
        return {'ok': True}

    def edit_message_reply_markup(self, **kwargs):
        return {'ok': True}

    def send_chat_action(self, chat_id, action='typing'):
        self.actions.append((chat_id, action))


class _TmpFileMixin:
    def setUp(self):
        super().setUp()
        self._tmpdir = tempfile.TemporaryDirectory()
        self.ips_path = os.path.join(self._tmpdir.name, 'admin_ips.json')
        self._override = override_settings(ADMIN_ALLOWED_IPS_FILE=self.ips_path)
        self._override.enable()
        allowed_ips._cache['key'] = None
        allowed_ips._cache['ips'] = []
        self.api = FakeAPI()

    def tearDown(self):
        self._override.disable()
        self._tmpdir.cleanup()
        super().tearDown()


def _cq(data, tg_id=777):
    return {
        'id': 'cb1',
        'data': data,
        'from': {'id': tg_id},
        'message': {'message_id': 5, 'chat': {'id': tg_id}},
    }


@patch('servermonitor.handlers.is_owner', return_value=True)
class IpHandlersTest(_TmpFileMixin, TestCase):
    def test_ip_panel_sent(self, _owner):
        handled = handle_ip_command(
            '/ip', {'from': {'id': 777}, 'text': '/ip'}, self.api,
        )
        self.assertTrue(handled)
        self.assertIn('Admin IP Allowlist', self.api.sent[0][1])

    def test_ip_add_command_asks_confirm_then_writes(self, _owner):
        handle_ip_command(
            '/ip', {'from': {'id': 777}, 'text': '/ip add 84.54.12.7 uy'}, self.api,
        )
        # Confirm prompt with the encoded callback, nothing written yet.
        self.assertEqual(load_data()['ips'], [])
        markup = self.api.sent[0][2]['reply_markup']
        confirm_cb = markup['inline_keyboard'][0][0]['callback_data']
        self.assertEqual(confirm_cb, f'ipaok_{encode_ip("84.54.12.7")}')

        from servermonitor.ip_handlers import handle_ip_callback
        self.assertTrue(handle_ip_callback(confirm_cb, _cq(confirm_cb), self.api))
        self.assertEqual(load_data()['ips'][0]['ip'], '84.54.12.7')

    def test_bare_ip_text_offers_add(self, _owner):
        offered = maybe_offer_ip_add({'from': {'id': 777}, 'text': ' 10.20.30.40 '}, self.api)
        self.assertTrue(offered)
        self.assertIn('10.20.30.40', self.api.sent[0][1])

    def test_non_ip_text_ignored(self, _owner):
        self.assertFalse(maybe_offer_ip_add({'from': {'id': 777}, 'text': 'salom'}, self.api))
        self.assertEqual(self.api.sent, [])

    def test_deep_link_payload(self, _owner):
        token = encode_ip('203.0.113.7')
        self.assertTrue(handle_start_payload(f'addip_{token}', {'id': 777}, self.api))
        self.assertIn('203.0.113.7', self.api.sent[0][1])

    def test_delete_flow(self, _owner):
        add_ip('84.54.12.7')
        from servermonitor.ip_handlers import handle_ip_callback
        token = encode_ip('84.54.12.7')
        handle_ip_callback(f'ipdok_{token}', _cq(f'ipdok_{token}'), self.api)
        self.assertEqual(load_data()['ips'], [])

    def test_clear_all_flow(self, _owner):
        from servermonitor.ip_handlers import handle_ip_callback
        add_ip('84.54.12.7')
        add_ip('10.1.2.3')
        # Delete menu now offers the clear-all button
        handle_ip_callback('ip_delmenu', _cq('ip_delmenu'), self.api)
        rows = self.api.edited[0]['reply_markup']['inline_keyboard']
        callbacks = [b['callback_data'] for row in rows for b in row]
        self.assertIn('ipdall', callbacks)
        # Confirm prompt carries the count, nothing removed yet
        handle_ip_callback('ipdall', _cq('ipdall'), self.api)
        self.assertIn('2', self.api.edited[1]['text'])
        self.assertEqual(len(load_data()['ips']), 2)
        # Execute → dynamic list empty, history records the wipe
        handle_ip_callback('ipdallok', _cq('ipdallok'), self.api)
        self.assertEqual(load_data()['ips'], [])
        self.assertEqual(load_data()['history'][-1]['op'], 'clear')
        self.assertIn('2', self.api.sent[0][1])  # "2 ta IP o'chirildi"

    def test_clear_all_hidden_for_single_entry(self, _owner):
        from servermonitor.ip_handlers import handle_ip_callback
        add_ip('84.54.12.7')
        handle_ip_callback('ip_delmenu', _cq('ip_delmenu'), self.api)
        rows = self.api.edited[0]['reply_markup']['inline_keyboard']
        callbacks = [b['callback_data'] for row in rows for b in row]
        self.assertNotIn('ipdall', callbacks)

    def test_clear_all_on_empty_list(self, _owner):
        from servermonitor.ip_handlers import handle_ip_callback
        self.assertTrue(handle_ip_callback('ipdallok', _cq('ipdallok'), self.api))
        self.assertIn('bo\'sh', self.api.sent[0][1])

    def test_non_owner_callback_blocked(self, owner_mock):
        owner_mock.return_value = False
        from servermonitor.ip_handlers import handle_ip_callback
        token = encode_ip('84.54.12.7')
        self.assertTrue(handle_ip_callback(f'ipaok_{token}', _cq(f'ipaok_{token}'), self.api))
        self.assertEqual(load_data()['ips'], [])  # write refused
        self.assertIn('owner', self.api.answered[0][1].lower())


@patch('servermonitor.handlers.is_owner', return_value=True)
class PanelAndRestartTest(_TmpFileMixin, TestCase):
    def test_panel_callback_routes_to_ip_panel(self, _owner):
        handled = handle_server_callback('pnl_ip', _cq('pnl_ip'), self.api)
        self.assertTrue(handled)
        self.assertIn('Admin IP Allowlist', self.api.sent[0][1])

    def test_restart_requires_confirm(self, _owner):
        handled = handle_server_callback('rst_jaysonkhan', _cq('rst_jaysonkhan'), self.api)
        self.assertTrue(handled)
        text = self.api.sent[0][1]
        self.assertIn('jaysonkhan', text)
        markup = self.api.sent[0][2]['reply_markup']
        self.assertEqual(
            markup['inline_keyboard'][0][0]['callback_data'], 'rstok_jaysonkhan',
        )

    def test_restart_unknown_unit_rejected(self, _owner):
        handle_server_callback('rstok_evil-unit', _cq('rstok_evil-unit'), self.api)
        self.assertIn('Noma', self.api.answered[0][1])

    def test_restart_cancel(self, _owner):
        self.assertTrue(handle_server_callback('rst_cancel', _cq('rst_cancel'), self.api))

    def test_edustats_bot_confirm_carries_uzbmb_warning(self, _owner):
        handle_server_callback('rst_edustats-bot', _cq('rst_edustats-bot'), self.api)
        self.assertIn('uzbmb', self.api.sent[0][1])


class InventoryTest(TestCase):
    def test_paused_vaygo_not_monitored(self):
        # Vaygo pauzada (2026-12-15): servislar serverdan olib tashlangan.
        units = {c['unit'] for c in MONITORED_SERVICES}
        self.assertNotIn('vaygo-web', units)
        self.assertNotIn('vaygo-bot', units)

    def test_restartable_is_apps_plus_nginx(self):
        self.assertIn('nginx', _RESTARTABLE_UNITS)
        self.assertNotIn('postgresql@16-main', _RESTARTABLE_UNITS)
        self.assertNotIn('redis-server', _RESTARTABLE_UNITS)

    def test_v2_commands_registered(self):
        for cmd in ('/panel', '/ip', '/web', '/ssl', '/errors', '/top', '/db', '/restart'):
            self.assertIn(cmd, SERVER_COMMANDS)


class BotI18nTest(TestCase):
    """Catalogue integrity + language resolution + ru rendering."""

    def test_every_key_has_both_languages(self):
        from core.bot_i18n import LANGS, TEXTS
        missing = [
            (key, lang)
            for key, entry in TEXTS.items()
            for lang in LANGS
            if not entry.get(lang)
        ]
        self.assertEqual(missing, [])

    def test_t_fallbacks(self):
        from core.bot_i18n import t
        self.assertEqual(t('no.such.key', 'ru'), 'no.such.key')
        # Bad params never raise — returns the raw template
        self.assertIn('{unit}', t('restart.starting_toast', 'uz'))

    def test_resolve_lang_precedence(self):
        from interactions.models import BotChatPref
        from interactions.notifications.lang import resolve_lang, set_lang
        # No pref → Telegram client language decides
        self.assertEqual(resolve_lang({'id': 5, 'language_code': 'ru'}), 'ru')
        self.assertEqual(resolve_lang({'id': 5, 'language_code': 'en'}), 'uz')
        self.assertEqual(resolve_lang({'id': 5}), 'uz')
        # Explicit pref overrides the client language
        self.assertTrue(set_lang(5, 'ru'))
        self.assertEqual(resolve_lang({'id': 5, 'language_code': 'en'}), 'ru')
        self.assertEqual(BotChatPref.objects.get(chat_id=5).language, 'ru')
        # Invalid language rejected
        self.assertFalse(set_lang(5, 'fr'))

    def test_command_sets_differ_per_language(self):
        from servermonitor.management.commands.register_bot_commands import (
            COMMAND_ORDER,
            _commands_for,
        )
        uz = _commands_for('uz')
        ru = _commands_for('ru')
        self.assertEqual(len(uz), len(COMMAND_ORDER))
        self.assertIn({'command': 'lang', 'description': 'Til / Язык'}, uz)
        by_cmd_ru = {c['command']: c['description'] for c in ru}
        self.assertIn('Панель управления', by_cmd_ru['panel'])
        self.assertIn('Перезапуск', by_cmd_ru['restart'])

    def test_public_set_hides_admin_commands(self):
        from servermonitor.management.commands.register_bot_commands import (
            PUBLIC_COMMANDS,
            _commands_for,
        )
        public = _commands_for('uz', PUBLIC_COMMANDS)
        names = {c['command'] for c in public}
        self.assertEqual(names, {'start', 'notifications', 'lang'})
        self.assertNotIn('restart', names)
        self.assertNotIn('backup', names)

    def test_owner_chat_scope_registration(self):
        from servermonitor.management.commands.register_bot_commands import (
            COMMAND_ORDER,
            register_owner_commands,
        )
        api = FakeAPI()
        self.assertTrue(register_owner_commands(api, 777, 'ru'))
        method, payload = api.posts[0]
        self.assertEqual(method, 'setMyCommands')
        self.assertEqual(payload['scope'], {'type': 'chat', 'chat_id': 777})
        self.assertEqual(len(payload['commands']), len(COMMAND_ORDER))
        self.assertIn('Панель управления', payload['commands'][0]['description'])

    def test_profile_texts_fit_telegram_limits(self):
        from core.bot_i18n import t
        for lang in ('uz', 'ru'):
            self.assertLessEqual(len(t('bot.name', lang)), 64)
            self.assertLessEqual(len(t('bot.description', lang)), 512)
            self.assertLessEqual(len(t('bot.short', lang)), 120)

    def test_webhook_lang_callback_persists(self):
        from interactions.notifications.lang import resolve_lang
        from interactions.notifications.webhook import TelegramWebhookView
        view = TelegramWebhookView()
        view.api = FakeAPI()
        view._set_language({'id': 'cb9', 'data': 'lang_ru', 'from': {'id': 909}})
        self.assertEqual(resolve_lang({'id': 909}), 'ru')
        self.assertIn('Русский', view.api.sent[0][1])


@patch('servermonitor.handlers.is_owner', return_value=True)
class RussianRenderTest(_TmpFileMixin, TestCase):
    """A ru-client owner gets Russian UI without any explicit pref."""

    def test_ip_panel_in_russian(self, _owner):
        message = {
            'from': {'id': 777, 'language_code': 'ru'},
            'text': '/ip',
        }
        handle_ip_command('/ip', message, self.api)
        text = self.api.sent[0][1]
        self.assertIn('Админ IP Allowlist', text)
        self.assertIn('Динамические', text)

    def test_restart_confirm_in_russian(self, _owner):
        cq = _cq('rst_jaysonkhan')
        cq['from']['language_code'] = 'ru'
        handle_server_callback('rst_jaysonkhan', cq, self.api)
        self.assertIn('Перезапустить', self.api.sent[0][1])

    def test_owner_start_menu_in_russian(self, _owner):
        from interactions.notifications.webhook import TelegramWebhookView
        view = TelegramWebhookView()
        view.api = FakeAPI()
        menu = view._owner_start_menu('ru')
        self.assertIn('Здравствуйте', menu)
        self.assertIn('Мониторинг', menu)
        self.assertIn('/panel', menu)

    def test_formatters_russian(self, _owner):
        text = format_ssl_checks([SslCheck('uzexam.uz', 5, '2026-07-23')], lang='ru')
        self.assertIn('осталось 5 дн.!', text)
        web = format_web_checks(
            [HttpCheck('uzexam.uz', 'https://y/', 0, 8000, error='timeout')], lang='ru',
        )
        self.assertIn('нет соединения', web)


class FormatterSmokeTest(TestCase):
    def test_web_checks(self):
        text = format_web_checks([
            HttpCheck('jaysonkhan.com', 'https://x/', 200, 120),
            HttpCheck('uzexam.uz', 'https://y/', 0, 8000, error='timeout'),
            HttpCheck('edustats bot API', 'http://127.0.0.1:8433/', 200, 12, internal=True),
        ])
        self.assertIn('jaysonkhan.com', text)
        self.assertIn('ulanish yo', text)
        self.assertIn('Ichki API', text)

    def test_ssl_checks(self):
        text = format_ssl_checks([
            SslCheck('jaysonkhan.com', 55, '2026-09-11'),
            SslCheck('uzexam.uz', 5, '2026-07-23'),
            SslCheck('vaygo.uz', -1, '', error='timeout'),
        ])
        self.assertIn('55 kun', text)
        self.assertIn('5 kun qoldi!', text)

    def test_error_scan(self):
        text = format_error_scan([
            ErrorScan('jaysonkhan', 0),
            ErrorScan('uzexam', 42, sample='ValueError: boom <tag>'),
        ], hours=6)
        self.assertIn('42 ta', text)
        self.assertIn('&lt;tag&gt;', text)  # sample is HTML-escaped

    def test_db_report(self):
        text = format_db_report(
            [{'name': 'uzexam_db', 'size': '1200 MB'}], 17, '',
        )
        self.assertIn('uzexam_db', text)
        self.assertIn('17', text)
        err_text = format_db_report([], 0, 'psql xato')
        self.assertIn('psql xato', err_text)


# ── check_cpu_alert: bo'ron-himoyasi (2026-09-10) ────────────────────────────

_CPU_CMD = 'servermonitor.management.commands.check_cpu_alert'


def _cpu(load: float, percent: float = 99.0):
    from servermonitor.metrics import CpuCoreInfo, CpuMetrics
    return CpuMetrics(
        total_percent=percent, core_count=6,
        cores=[CpuCoreInfo(core=i, percent=percent) for i in range(6)],
        load_avg_1=load, load_avg_5=load, load_avg_15=load,
    )


class CpuAlertBurstGuardTest(TestCase):
    """Cron :01 bo'roni (bir vaqtda boot bo'ladigan Django-jarayonlar) 5 s
    namunada 6/6 yadroni 100% ko'rsatadi-yu, load 1 atrofida qoladi — bu
    page emas. Haqiqiy overload = issiq yadrolar + load ≥ 0.8×yadro, ketma-ket."""

    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.api = FakeAPI()
        from types import SimpleNamespace
        self.patches = [
            patch(f'{_CPU_CMD}._STATE_FILE', os.path.join(self.tmp.name, 'consec')),
            patch(f'{_CPU_CMD}.Command._check_disk', lambda self: None),
            patch(f'{_CPU_CMD}.time.sleep'),
            patch(f'{_CPU_CMD}.TelegramBotAPI', return_value=self.api),
            patch(f'{_CPU_CMD}.SiteSettingsService'),
            patch('interactions.notifications.lang.owner_lang', return_value='uz'),
        ]
        started = [p.start() for p in self.patches]
        self.sleep = started[2]
        started[4].get.return_value = SimpleNamespace(telegram_owner_id=777)

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()
        super().tearDown()

    def _run(self, cpu, **opts):
        from io import StringIO
        from django.core.management import call_command
        out = StringIO()
        with patch(f'{_CPU_CMD}.collect_cpu', return_value=cpu):
            call_command('check_cpu_alert', stdout=out, stderr=StringIO(), **opts)
        return out.getvalue()

    def test_default_delay_moves_the_sample_past_the_cron_boot_burst(self):
        self._run(_cpu(load=0.9, percent=5.0))
        self.sleep.assert_called_once_with(20.0)

    def test_delay_zero_samples_immediately(self):
        self._run(_cpu(load=0.9, percent=5.0), delay=0)
        self.sleep.assert_not_called()

    def test_hot_cores_with_low_load_never_page(self):
        for _ in range(3):
            out = self._run(_cpu(load=1.2))
        self.assertIn('load_1=1.2', out)
        self.assertEqual(self.api.sent, [])

    def test_sustained_overload_pages_on_second_consecutive_run(self):
        first = self._run(_cpu(load=5.4))
        self.assertIn('1/2', first)
        self.assertEqual(self.api.sent, [])
        second = self._run(_cpu(load=5.4))
        self.assertIn('CPU alert sent', second)
        self.assertEqual(len(self.api.sent), 1)
        self.assertEqual(self.api.sent[0][0], 777)

    def test_low_load_run_resets_the_consecutive_counter(self):
        self._run(_cpu(load=5.4))          # 1/2
        self._run(_cpu(load=1.0))          # burst → reset
        out = self._run(_cpu(load=5.4))    # yana 1/2, page emas
        self.assertIn('1/2', out)
        self.assertEqual(self.api.sent, [])

    def test_load_gate_can_be_disabled(self):
        self._run(_cpu(load=1.2), load_factor=0)
        self._run(_cpu(load=1.2), load_factor=0)
        self.assertEqual(len(self.api.sent), 1)


class MonthlyLogReportCountTest(TestCase):
    """security.log repeats the security lines of django_errors.log; the report must not add them up."""

    def test_blocked_scans_and_ips_are_counted_once(self):
        import os
        import tempfile

        from servermonitor.management.commands.monthly_log_report import build_summary, parse_log

        line = 'security_middleware {pid}[Security] Blocked extension request from 203.0.113.9: /info.php'
        with tempfile.TemporaryDirectory() as tmp:
            err, sec = os.path.join(tmp, 'django_errors.log'), os.path.join(tmp, 'security.log')
            with open(err, 'w') as fh:
                fh.write(''.join(f'WARNING 2026-11-0{d} 10:00:00,000 {line.format(pid="1 2 ")}\n' for d in (1, 2, 3)))
            with open(sec, 'w') as fh:
                fh.write(''.join(f'[SECURITY] WARNING 2026-11-0{d} 10:00:00,000 {line.format(pid="")}\n' for d in (1, 2, 3)))
            stats = parse_log(err), parse_log(sec)
        self.assertEqual([s['blocked'] for s in stats], [3, 3])
        summary = build_summary('Noyabr 2026', 'host', *stats, lang='uz')
        self.assertIn('<code>203.0.113.9</code> ×3', summary)
        self.assertNotIn('×6', summary)

