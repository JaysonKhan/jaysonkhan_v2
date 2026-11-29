"""Team intro (uz / ru / en): the crew are AI agents, so the page must not read like a hired studio.

Owner's decision, 2026-11-30. The xo line is the owner's own wording and stays as it is. A column is
rewritten only while it still holds the old seeded text, so an edit made in the admin is kept.
"""
from django.db import migrations

OLD = {'uz': 'Kichik studio — full-stack quruvchilar, dizaynerlar, operatorlar. Muammoga mos qurolni tanlaymiz.', 'ru': 'Небольшая студия — full-stack строители, дизайнеры, операторы.', 'en': 'A small studio of full-stack builders, designers and operators.'}
NEW = {'uz': "Bir asoschi va AI agentlar jamoasi. Har bir agent o'z yo'nalishini yuritadi, yo'nalish va yakuniy qaror esa inson zimmasida.", 'ru': 'Один основатель и команда ИИ-агентов. Каждый агент ведёт своё направление, а курс и итоговое решение остаются за человеком.', 'en': 'One founder and a crew of AI agents. Each agent runs its own lane; the direction and the final call stay with a human.'}


def rewrite(apps, source, target):
    SiteSettings = apps.get_model('core', 'SiteSettings')
    site = SiteSettings.objects.filter(pk=1).first()
    if site is None:
        return
    changed = []
    for lang, text in target.items():
        field = f'team_intro_{lang}'
        if getattr(site, field) == source[lang]:
            setattr(site, field, text)
            changed.append(field)
    if changed:
        site.save(update_fields=changed)


def forwards(apps, schema_editor):
    rewrite(apps, OLD, NEW)


def backwards(apps, schema_editor):
    rewrite(apps, NEW, OLD)


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0043_sitesettings_instagram_url'),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
