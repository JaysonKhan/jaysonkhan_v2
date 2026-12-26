from django.test import TestCase
from django.urls import reverse
from django.utils.translation import override
from portfolio.models import Project, Skill
from portfolio.services import PortfolioRepository


class SkillModelTest(TestCase):
    def test_default_category_is_valid(self):
        skill = Skill(name='Flutter')
        skill.full_clean()
        skill.save()
        self.assertEqual(skill.category, 'mobile')


class PortfolioRepositoryTest(TestCase):
    def setUp(self):
        self.bot_project = Project.objects.create(
            title='Bot Project',
            slug='bot-project',
            is_bot=True,
            is_visible=True,
        )
        self.hidden_bot = Project.objects.create(
            title='Hidden Bot',
            slug='hidden-bot',
            is_bot=True,
            is_visible=False,
        )
        self.non_bot = Project.objects.create(
            title='Regular App',
            slug='regular-app',
            is_bot=False,
            is_visible=True,
        )

    def test_get_bot_projects_includes_flag_and_only_visible(self):
        slugs = set(PortfolioRepository.get_bot_projects().values_list('slug', flat=True))
        self.assertIn(self.bot_project.slug, slugs)
        self.assertNotIn(self.hidden_bot.slug, slugs)
        self.assertNotIn(self.non_bot.slug, slugs)


class ProjectApiPermissionsTest(TestCase):
    def setUp(self):
        Project.objects.create(
            title='Visible App',
            slug='visible-app',
            is_visible=True,
        )
        Project.objects.create(
            title='Hidden App',
            slug='hidden-app',
            is_visible=False,
        )

    def test_projects_list_is_public_and_filters_hidden(self):
        response = self.client.get('/api/projects/')
        self.assertEqual(response.status_code, 200)

        payload = response.json()
        self.assertIn('results', payload)
        slugs = [item['slug'] for item in payload['results']]
        self.assertIn('visible-app', slugs)
        self.assertNotIn('hidden-app', slugs)


def sign_in_visitor(client):
    """The gallery wall is for signed-in visitors: give the test client a Telegram visitor."""
    from telegram.models import TelegramEntity
    visitor = TelegramEntity.objects.create(telegram_id=777001, first_name='Guest')
    session = client.session
    session['tg_profile_id'] = visitor.pk
    session.save()
    return visitor


class GalleryWallTest(TestCase):
    def setUp(self):
        from portfolio.models import GalleryImage
        for i in range(3):
            GalleryImage.objects.create(
                image=f'gallery/test-{i}.jpg', hint=f'Kadr {i}',
                width=600, height=400, order=i,
            )
        GalleryImage.objects.create(
            image='gallery/hidden.jpg', hint='Yashirin',
            width=600, height=400, is_visible=False,
        )

    def test_the_newest_photo_comes_first_and_order_only_breaks_a_tie(self):
        import datetime

        from django.urls import reverse
        from portfolio.models import GalleryImage
        for hint, day, order in (('eski', (2024, 5, 2), 0), ('yangi-2', (2026, 10, 11), 2),
                                 ('yangi-1', (2026, 10, 11), 1), ('eng-yangi', (2026, 11, 21), 9)):
            GalleryImage.objects.create(image=f'gallery/{hint}.jpg', hint=hint, width=600, height=400,
                                        order=order, taken_on=datetime.date(*day))
        sign_in_visitor(self.client)
        hints = [i['hint'] for i in self.client.get(reverse('gallery_feed')).json()['images']]
        self.assertEqual([h.split(' · ')[0] for h in hints],
                         ['eng-yangi', 'yangi-1', 'yangi-2', 'eski',   # by the day it was taken
                          'Kadr 0', 'Kadr 1', 'Kadr 2'])               # undated frames go last

    def test_the_day_follows_the_caption_in_the_language_of_the_page(self):
        import datetime

        from django.utils import translation
        from portfolio.models import GalleryImage
        frame = GalleryImage(hint_xo="Nefrit ko'li", hint_uz="Nefrit ko'li.", hint_ru='Озеро…', hint_en='Lake',
                             taken_on=datetime.date(2026, 5, 17))
        for lang, caption in (('xo', "Nefrit ko'li · 2026 17-may"), ('uz', "Nefrit ko'li · 2026-yil 17-may"),
                              ('ru', 'Озеро… · 17 мая 2026'), ('en', 'Lake · May 17, 2026')):
            with self.subTest(lang=lang), translation.override(lang):
                self.assertEqual(frame.caption, caption)

    def test_a_frame_without_words_shows_the_day_alone(self):
        import datetime

        from django.urls import reverse
        from django.utils import translation
        from portfolio.models import GalleryImage
        GalleryImage.objects.create(image='gallery/new.jpg', width=600, height=400,
                                    taken_on=datetime.date(2026, 11, 21))
        sign_in_visitor(self.client)
        with translation.override('uz'):
            home, feed = reverse('home'), reverse('gallery_feed')
        self.assertEqual(self.client.get(feed).json()['images'][0]['hint'], '2026-yil 21-noyabr')
        self.assertContains(self.client.get(home), '<figcaption class="gw-hint">2026-yil 21-noyabr</figcaption>')

    def test_an_old_frame_can_show_the_year_alone_or_no_date(self):
        import datetime

        from django.utils import translation
        from portfolio.models import GalleryImage
        day = datetime.date(2008, 1, 1)
        year = GalleryImage(hint_xo='Jayson', taken_on=day, date_shown='year')
        for lang, text in (('xo', '2008-yil'), ('uz', '2008-yil'), ('ru', '2008'), ('en', '2008')):
            with self.subTest(lang=lang), translation.override(lang):
                self.assertEqual(year.caption, f'Jayson · {text}')
        with translation.override('xo'):
            self.assertEqual(GalleryImage(hint_xo='2004-yil qish.', taken_on=day, date_shown='none').caption,
                             '2004-yil qish.')  # the caption itself tells the time
            self.assertEqual(GalleryImage(hint_xo='Sanasiz').caption, 'Sanasiz')

    def test_the_admin_asks_for_the_day_a_photo_was_taken(self):
        from django.contrib import admin
        from portfolio.models import GalleryImage
        form = admin.site._registry[GalleryImage].get_form(None)
        self.assertTrue(form.base_fields['taken_on'].required)

    def test_feed_returns_visible_images_with_aspect(self):
        from django.urls import reverse
        sign_in_visitor(self.client)
        resp = self.client.get(reverse('gallery_feed'))
        data = resp.json()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(data['total'], 3)
        self.assertFalse(data['has_next'])
        self.assertEqual(len(data['images']), 3)
        self.assertEqual(data['images'][0]['ar'], '1.5000')
        self.assertNotIn('Yashirin', [i['hint'] for i in data['images']])

    def test_home_renders_gallery_section(self):
        from django.urls import reverse
        sign_in_visitor(self.client)
        resp = self.client.get(reverse('home'))
        self.assertContains(resp, 'gallery-wall')
        self.assertContains(resp, 'data-feed-url')

    def test_a_guest_gets_no_frame_only_the_invitation_to_sign_in(self):
        from django.urls import reverse
        home = self.client.get(reverse('home'))
        self.assertNotContains(home, 'gallery/test-')
        self.assertNotContains(home, 'id="gallery-wall"')
        self.assertContains(home, 'gw-locked')
        self.assertContains(home, reverse('sign_in'))
        feed = self.client.get(reverse('gallery_feed'))
        self.assertEqual(feed.status_code, 401)
        self.assertNotIn('images', feed.json())

    def test_a_google_account_and_the_owner_see_the_wall_too(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse
        from livebridge.models import Account
        from livebridge.session import SESSION_KEY

        account = Account.objects.create(google_sub='g-1', email='person@example.com', name='A Person')
        session = self.client.session
        session[SESSION_KEY] = account.pk
        session.save()
        self.assertEqual(len(self.client.get(reverse('gallery_feed')).json()['images']), 3)

        owner = self.client_class()
        owner.force_login(get_user_model().objects.create(email='owner@example.com', is_staff=True))
        self.assertContains(owner.get(reverse('home')), 'id="gallery-wall"')


class GalleryCoverTest(TestCase):
    """Cover (anime) bo'lsa devor cover'ni, lightbox esa asosiy rasmni beradi."""

    def test_feed_uses_cover_for_display_and_image_for_full(self):
        from django.urls import reverse
        from portfolio.models import GalleryImage
        GalleryImage.objects.create(
            image='gallery/real.jpg', cover='gallery/covers/anime.jpg',
            hint='Kadr', width=1000, height=500,
            cover_width=800, cover_height=800, order=0,
        )
        sign_in_visitor(self.client)
        data = self.client.get(reverse('gallery_feed')).json()
        item = data['images'][0]
        # Devorda cover ko'rinadi (kvadrat), lightbox asosiy rasmni (2:1) ochadi
        self.assertIn('covers/anime.jpg', item['url'])
        self.assertEqual(item['ar'], '1.0000')
        self.assertIn('real.jpg', item['full'])
        self.assertEqual(item['full_ar'], '2.0000')

    def test_feed_falls_back_to_image_when_no_cover(self):
        from django.urls import reverse
        from portfolio.models import GalleryImage
        GalleryImage.objects.create(
            image='gallery/plain.jpg', hint='Oddiy',
            width=600, height=400, order=0,
        )
        sign_in_visitor(self.client)
        item = self.client.get(reverse('gallery_feed')).json()['images'][0]
        self.assertIn('plain.jpg', item['url'])
        self.assertIn('plain.jpg', item['full'])
        self.assertEqual(item['ar'], '1.5000')


class GalleryDimensionRefreshTest(TestCase):
    """Fayl almashtirilganda o'lchamlar qayta o'qiladi (eski --ar layoutni buzmasin)."""

    @staticmethod
    def _png(w, h):
        from io import BytesIO

        from PIL import Image as PILImage
        buf = BytesIO()
        PILImage.new('RGB', (w, h)).save(buf, format='PNG')
        return buf.getvalue()

    def test_replacing_image_refreshes_dimensions(self):
        import tempfile

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from portfolio.models import GalleryImage
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                g = GalleryImage.objects.create(
                    image=SimpleUploadedFile('a.png', self._png(10, 20), 'image/png'),
                    hint='Kadr',
                )
                self.assertEqual((g.width, g.height), (10, 20))
                g.image = SimpleUploadedFile('b.png', self._png(30, 15), 'image/png')
                g.save()
                g.refresh_from_db()
                self.assertEqual((g.width, g.height), (30, 15))

    def test_clearing_cover_resets_cover_dimensions(self):
        from portfolio.models import GalleryImage
        g = GalleryImage.objects.create(
            image='gallery/x.jpg', hint='K', width=600, height=400,
            cover='gallery/covers/x.jpg', cover_width=800, cover_height=800,
        )
        g.cover = None
        g.save()
        g.refresh_from_db()
        self.assertEqual((g.cover_width, g.cover_height), (0, 0))
        # Fallback: devorda endi asosiy rasm aspekti ishlaydi
        self.assertEqual(g.display_aspect_css, '1.5000')

    def test_feed_survives_garbage_page_param(self):
        from django.urls import reverse
        from portfolio.models import GalleryImage
        GalleryImage.objects.create(
            image='gallery/x.jpg', hint='K', width=600, height=400,
        )
        sign_in_visitor(self.client)
        for bad in ('abc', '-3', '', '9999'):
            resp = self.client.get(reverse('gallery_feed'), {'page': bad})
            self.assertEqual(resp.status_code, 200)


class TeamModalTest(TestCase):
    """Jamoa sahifasi: modal payload (json_script) + karta trigger atributlari."""

    def test_team_page_renders_payload_and_triggers(self):
        from django.urls import reverse
        from portfolio.models import TeamMember
        TeamMember.objects.create(
            name='Nova', role='Backend', bio='Bio matn', skills='Django, DRF',
            photo='team/nova.png',
            quote='Kod — she\'r', years_experience=3,
        )
        resp = self.client.get(reverse('team'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'data-team-id')
        self.assertContains(resp, 'id="team-data"')
        self.assertContains(resp, 'images/agents/nova.webp', count=2)  # card and dialog
        self.assertNotContains(resp, 'team/nova.png')
        self.assertContains(resp, 'team-modal.js')
        # the modal opens with the dust effect, so its script has to be loaded first
        html = resp.content.decode()
        self.assertLess(html.index('js/dust.js'), html.index('js/team-modal.js'))

    def member(self, **fields):
        from portfolio.models import TeamMember
        defaults = {'name': 'Nova', 'role': 'Backend', 'bio': 'Bio matn'}
        return TeamMember.objects.create(**{**defaults, **fields})

    def team_page(self):
        import json
        import re

        from core.models import SiteSettings
        from django.urls import reverse
        from django.utils import translation
        with translation.override('en'):
            site = SiteSettings.load()
            site.team_intro = 'A small studio.'  # short, so the description goes on with the crew's roles
            site.save()
            resp = self.client.get(reverse('team'))
        html = resp.content.decode()
        payload = json.loads(re.search(r'<script id="team-data" type="application/json">(.*?)</script>', html, re.S).group(1))
        return resp, html, payload

    def test_a_member_is_an_ai_agent_unless_told_otherwise_and_the_page_says_so(self):
        nova = self.member()
        self.assertTrue(nova.is_ai_agent)
        resp, html, payload = self.team_page()
        self.assertIn('<span class="tag tag--ai">AI agent</span>', html)            # on the card
        self.assertIn('aria-label="Nova — Backend (AI agent)"', html)
        self.assertIn('class="team-legend"', html)                                  # and explained above the cards
        self.assertIn('not a person', html)
        self.assertIn('data-label-ai="AI agent"', html)                             # the modal's badge text
        self.assertIs(payload[str(nova.pk)]['ai'], True)
        self.assertIn('AI agents: Backend', resp.context['meta_description'])       # the search snippet too
        self.assertNotIn('team-card__meta', html)                                   # no "years of experience" for an agent

    def test_a_human_member_carries_no_ai_flag(self):
        human = self.member(name='Ali', role='Designer', is_ai_agent=False, years_experience=4)
        resp, html, payload = self.team_page()
        self.assertNotIn('<span class="tag tag--ai">', html)
        self.assertNotIn('team-legend', html)
        self.assertIn('aria-label="Ali — Designer"', html)
        self.assertIs(payload[str(human.pk)]['ai'], False)
        self.assertNotIn('AI agents', resp.context['meta_description'])
        self.assertIn('<span class="team-card__meta">4 y</span>', html)             # a person keeps their years

    def test_the_page_lists_the_crew_only(self):
        self.member()
        _resp, html, _payload = self.team_page()
        self.assertNotIn('open-card', html)  # the "open position" card was taken off (owner, 2026-11-30)

    def test_a_mixed_team_flags_only_its_agents(self):
        self.member()
        self.member(name='Ali', role='Designer', is_ai_agent=False)
        resp, html, _payload = self.team_page()
        self.assertEqual(html.count('<span class="tag tag--ai">AI agent</span>'), 2)  # one card + the legend
        self.assertNotIn('AI agents', resp.context['meta_description'])                # not a team of agents only

    def test_portrait_series_only_replaces_the_seven_original_ai_uploads(self):
        from django.contrib.staticfiles import finders
        from portfolio.models import AGENT_PORTRAITS, TeamMember

        self.assertEqual(len(AGENT_PORTRAITS), 7)
        for original, key in AGENT_PORTRAITS.items():
            with self.subTest(photo=original):
                member = TeamMember(name='Custom name', photo=original)
                self.assertTrue(finders.find(f'images/agents/{key}.webp'))
                self.assertEqual(member.portrait_url, f'/static/images/agents/{key}.webp')
                member.is_ai_agent = False
                self.assertEqual(member.portrait_url, member.photo.url)
        self.assertEqual(TeamMember(name='Nova').portrait_url, '')

    def test_a_member_has_one_portrait(self):
        import json

        from django.urls import reverse
        from portfolio.models import TeamMember
        TeamMember.objects.create(
            name='Aria', role='DevOps', bio='B', photo='team/aria-custom.png',
        )
        resp = self.client.get(reverse('team'))
        html = resp.content.decode()
        start = html.index('id="team-data"')
        payload = html[html.index('>', start) + 1:html.index('</script>', start)]
        data = json.loads(payload)
        member = list(data.values())[0]
        self.assertEqual(member['photo'], '/media/team/aria-custom.png')
        self.assertNotIn('photo_real', member)  # the "real person" portrait is gone: the crew are agents
        self.assertNotIn('Tap to reveal', html)


class ProjectDiscoveryTest(TestCase):
    @staticmethod
    def projects_url(lang="en"):
        with override(lang):
            return reverse("projects")

    def setUp(self):
        from core.models import SiteSettings
        from django.core.cache import cache
        settings = SiteSettings.load()
        settings.apps_section_visible = True
        settings.save()
        cache.clear()
        self.mobile = Project.objects.create(title_en='Mobile practice', slug='mobile-practice',
            play_store_url='https://play.google.com/store/apps/details?id=example', order=1)
        self.web = Project.objects.create(title_en='Web practice', slug='web-practice',
            web_page_url='https://example.com/', order=2)
        self.bot = Project.objects.create(title_en='Bot practice', slug='bot-practice',
            web_page_url='https://t.me/example', is_bot=True, order=3)
        Project.objects.create(title='Hidden', slug='hidden-practice', is_visible=False)

    def test_filters_agree_between_page_and_api(self):
        expected = {'mobile': {self.mobile.slug}, 'web': {self.web.slug}, 'bot': {self.bot.slug}}
        for kind, slugs in expected.items():
            with self.subTest(kind=kind):
                page = self.client.get(self.projects_url(), {'filter': kind})
                api = self.client.get(reverse("project-list"), {'filter': kind}, HTTP_ACCEPT_LANGUAGE='en')
                self.assertEqual({p.slug for p in page.context['projects']}, slugs)
                self.assertEqual({p['slug'] for p in api.json()['results']}, slugs)
                self.assertContains(page, 'aria-current="page"')

    def test_search_matches_technology_and_preserves_query_in_tabs(self):
        tech = Skill.objects.create(name='Flutter')
        self.mobile.technologies.add(tech)
        response = self.client.get(self.projects_url(), {'q': 'Flutter'})
        self.assertEqual([p.slug for p in response.context['projects']], [self.mobile.slug])
        self.assertTrue(all('q=Flutter' in t['url'] for t in response.context['filter_tabs']))
        api = self.client.get(reverse("project-list"), {'q': 'Flutter'}, HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual([p['slug'] for p in api.json()['results']], [self.mobile.slug])

    def test_mobile_continuation_does_not_pull_in_web_projects(self):
        for i in range(12):
            Project.objects.create(title_en=f'Mobile {i}', slug=f'mobile-{i}',
                play_store_url='https://example.com/app', order=10+i)
        page = self.client.get(self.projects_url(), {'filter': 'mobile'})
        first = {p.slug for p in page.context['projects']}
        api = self.client.get(reverse("project-list"), {'filter': 'mobile', 'page': 2}, HTTP_ACCEPT_LANGUAGE='en')
        following = {p['slug'] for p in api.json()['results']}
        self.assertEqual(len(first), 10)
        self.assertEqual(len(following), 3)
        self.assertFalse(first & following)
        self.assertNotIn(self.web.slug, following)

    def test_metric_dates_and_labels_survive_api_continuation(self):
        self.web.stats = [{'v':'85k+', 'l':'Published questions', 'as_of':'2026-09-21'}]
        self.web.save()
        api = self.client.get(reverse("project-list"), {'filter': 'web'}, HTTP_ACCEPT_LANGUAGE='ru')
        item = api.json()['results'][0]
        self.assertEqual(item['stats_as_of'], '2026-09-21')
        self.assertEqual(item['stats'][0]['l'], 'Опубликованных вопросов')
        self.assertContains(self.client.get(self.projects_url("ru")), 'datetime="2026-09-21"')


class ProjectFactsRefreshTest(TestCase):
    def test_seeders_are_repeatable_and_keep_verified_definitions(self):
        import io
        from django.core.management import call_command
        from core.models import SiteSettings
        from django.utils.translation import override
        for _ in range(2):
            call_command('apply_edtech_projects', stdout=io.StringIO())
            call_command('apply_edtech_founder_copy', stdout=io.StringIO())
        self.assertEqual(Project.objects.filter(slug__in=['uzexam','edustats','vaygo']).count(), 3)
        edustats = Project.objects.get(slug='edustats')
        self.assertEqual([s['v'] for s in edustats.stats], ['54k+', '208', '126'])
        uzexam = Project.objects.get(slug='uzexam')
        self.assertEqual([s['v'] for s in uzexam.stats], ['198k+', '46k+', '7'])
        self.assertIn('Flutter', list(uzexam.technologies.values_list('name', flat=True)))
        self.assertNotIn('Flutter', list(edustats.technologies.values_list('name', flat=True)))
        settings = SiteSettings.load()
        self.assertEqual((settings.stat_3_count, settings.stat_4_count), (198, 46))
        for lang in ('xo','uz','ru','en'):
            with override(lang):
                self.assertNotIn('52k+', edustats.short_description)
                self.assertNotIn('60k+', uzexam.short_description)
                self.assertEqual(self.client.get(reverse("projects")).status_code, 200)


class PartnerUtmFilterTest(TestCase):
    """Cross-site links to sibling properties carry utm_source=jaysonkhan."""

    def test_sibling_host_gets_utm_and_keeps_query(self):
        from portfolio.templatetags.partner_links import partner_utm

        out = partner_utm('https://uzexam.uz/c/dtm/?lang=uz#top', 'project_detail')
        self.assertTrue(out.startswith('https://uzexam.uz/c/dtm/?'))
        self.assertIn('lang=uz', out)
        self.assertIn('utm_source=jaysonkhan', out)
        self.assertIn('utm_medium=referral', out)
        self.assertIn('utm_campaign=project_detail', out)
        self.assertTrue(out.endswith('#top'))
        self.assertIn('utm_source=jaysonkhan', partner_utm('https://www.edustats.uz/universitet/1/'))

    def test_third_party_and_already_tagged_urls_untouched(self):
        from portfolio.templatetags.partner_links import partner_utm

        self.assertEqual(partner_utm('https://apply.tuit.uz/'), 'https://apply.tuit.uz/')
        self.assertEqual(partner_utm('https://notuzexam.uz/'), 'https://notuzexam.uz/')
        tagged = 'https://edustats.uz/?utm_source=x'
        self.assertEqual(partner_utm(tagged), tagged)
        self.assertEqual(partner_utm(''), '')

    def test_project_page_renders_tagged_live_link(self):
        Project.objects.create(title='UzExam', slug='uzexam-live', is_visible=True, web_page_url='https://uzexam.uz/')
        resp = self.client.get(reverse('project_detail', kwargs={'slug': 'uzexam-live'}), follow=True)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn('https://uzexam.uz/?utm_source=jaysonkhan&amp;utm_medium=referral&amp;utm_campaign=project_detail', html)


class ProjectHeroAndCompanyLogosTest(TestCase):
    """The project page's cover hero and logo; the companies shown with the work history."""

    GIF = (b'GIF87a\x01\x00\x01\x00\x80\x01\x00\x00\x00\x00ccc,\x00\x00'
           b'\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;')

    def upload(self, name):
        from django.core.files.uploadedfile import SimpleUploadedFile
        return SimpleUploadedFile(name, self.GIF, content_type='image/gif')

    def test_a_project_with_a_cover_and_logo_shows_both_in_its_hero(self):
        from django.urls import reverse
        from portfolio.models import Project
        project = Project.objects.create(title='Covered', slug='covered', short_description='s', is_visible=True,
                                         image=self.upload('cover.gif'), logo=self.upload('logo.gif'))
        try:
            html = self.client.get(reverse('project_detail', args=['covered'])).content.decode()
            self.assertIn('case-hero case-hero--cover', html)
            self.assertIn(f"--hero-cover: url('{project.image.url}')", html)
            self.assertIn(f'class="hero-view" data-lightbox data-full="{project.image.url}"', html)
            self.assertIn(f'<img src="{project.logo.url}" alt="Covered" class="case-hero__logo"', html)
            self.assertNotIn('aurora--page', html)
            self.assertNotIn('case-media', html)  # the cover is the hero's backdrop, not repeated below it
        finally:
            project.image.delete(save=False)
            project.logo.delete(save=False)

    def test_a_project_without_them_keeps_the_plain_hero(self):
        from django.urls import reverse
        from portfolio.models import Project
        Project.objects.create(title='Plain', slug='plain', short_description='s', is_visible=True)
        html = self.client.get(reverse('project_detail', args=['plain'])).content.decode()
        self.assertNotIn('case-hero--cover', html)
        self.assertNotIn('hero-view', html)
        self.assertNotIn('case-hero__logo', html)
        self.assertIn('aurora--page', html)

    def test_the_page_top_assembles_from_dust_when_it_opens(self):
        from django.urls import reverse
        from portfolio.models import Project
        Project.objects.create(title='Dusty', slug='dusty', short_description='s', is_visible=True)
        html = self.client.get(reverse('project_detail', args=['dusty'])).content.decode()
        self.assertIn('<div class="container case-hero__inner" data-dust-in>', html)
        self.assertIn('"dust-on", "dust-pending"', html)  # hidden until the script starts, shown anyway after a timeout
        self.assertLess(html.index('js/dust.js'), html.index('</head>'))

    def test_companies_show_their_logo_and_open_their_site(self):
        import datetime

        from django.urls import reverse
        from portfolio.models import Experience
        linked = Experience.objects.create(company='UzExam.uz', position='Founder', description='d',
                                           start_date=datetime.date(2026, 4, 1), is_current=True,
                                           company_url='https://uzexam.uz', company_logo=self.upload('uzexam.gif'))
        Experience.objects.create(company='Consort Group', position='Engineer', description='d',
                                  start_date=datetime.date(2026, 6, 1), is_current=True)
        try:
            for page in ('about', 'home'):
                with self.subTest(page=page):
                    html = self.client.get(reverse(page)).content.decode()
                    self.assertIn(f'<img src="{linked.company_logo.url}" alt="" class="exp-logo"', html)
                    self.assertIn('href="https://uzexam.uz" target="_blank" rel="noopener"', html)
                    self.assertIn('<span class="exp-logo" aria-hidden="true">C</span>', html)  # no logo: the initial
        finally:
            linked.company_logo.delete(save=False)
