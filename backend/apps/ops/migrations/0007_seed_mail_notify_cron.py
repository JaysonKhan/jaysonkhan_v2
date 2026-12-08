"""Seed the mail notifier cron.

Adds (idempotently):
  - mail_notify (on every delivery + every 5 min): announces new mail of
    admin@jaysonkhan.com in the Telegram admin group.

Unlike the other rows this one is not in the crontab: systemd starts it
(security/systemd/jaysonkhan-mailnotify.{service,path,timer}).

The schedule string is one `cron_health_check` knows the interval of, so a
notifier that stopped running is reported as overdue. deploy.sh runs it once
right after installing the units, so the first run exists before the next
hourly check.
"""
from django.db import migrations


CRONS = [
    {
        'command': 'mail_notify',
        'verbose_name': 'Yangi xat xabarnomasi',
        'description': (
            'admin@jaysonkhan.com qutisiga yangi xat tushganda Telegram admin guruhiga '
            '(Serverjon) xabar yuboradi: kimdan, mavzu, kelgan vaqti; taklifnomada '
            'uchrashuv boshlanishi. DMARC hisobotlari, root xatlari va ommaviy '
            'tarqatmalar jim o‘tadi. Crontab’da emas: systemd ishga tushiradi '
            '(jaysonkhan-mailnotify.path xat tushishi bilan, .timer har 5 daqiqada).'
        ),
        'schedule': '*/5 * * * *',
        'category': 'mail',
        'enabled': True,
    },
]


def seed(apps, schema_editor):
    ManagedCron = apps.get_model('ops', 'ManagedCron')
    for data in CRONS:
        ManagedCron.objects.update_or_create(
            command=data['command'],
            defaults={k: v for k, v in data.items() if k != 'command'},
        )


def unseed(apps, schema_editor):
    ManagedCron = apps.get_model('ops', 'ManagedCron')
    ManagedCron.objects.filter(command__in=[c['command'] for c in CRONS]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('ops', '0006_seed_indexnow_cron'),
    ]
    operations = [migrations.RunPython(seed, unseed)]
