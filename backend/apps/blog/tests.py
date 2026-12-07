from blog.models import Post
from blog.services import BlogRepository, BlogService
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class BlogServiceTest(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.author = user_model.objects.create_user(
            username='author1',
            email='author1@example.com',
            password='secret123',
        )

        self.published = Post.objects.create(
            title='Published Post',
            slug='published-post',
            author=self.author,
            excerpt='Published excerpt',
            content_rich='<p>Published</p>',
            is_published=True,
        )
        self.draft = Post.objects.create(
            title='Draft Post',
            slug='draft-post',
            author=self.author,
            excerpt='Draft excerpt',
            content_rich='<p>Draft</p>',
            is_published=False,
        )
        self.service = BlogService(BlogRepository())

    def test_get_all_published_posts_returns_only_published(self):
        slugs = set(self.service.get_all_published_posts().values_list('slug', flat=True))
        self.assertIn(self.published.slug, slugs)
        self.assertNotIn(self.draft.slug, slugs)

    def test_get_post_details_returns_none_for_missing_slug(self):
        self.assertIsNone(self.service.get_post_details('missing-slug'))


class BlogWebViewTest(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.author = user_model.objects.create_user(
            username='author2',
            email='author2@example.com',
            password='secret123',
        )
        self.published = Post.objects.create(
            title='Live Post',
            slug='live-post',
            author=self.author,
            excerpt='Live excerpt',
            content_rich='<p>Live</p>',
            is_published=True,
        )
        self.draft = Post.objects.create(
            title='Hidden Post',
            slug='hidden-post',
            author=self.author,
            excerpt='Hidden excerpt',
            content_rich='<p>Hidden</p>',
            is_published=False,
        )

    def test_blog_detail_returns_200_for_published_post(self):
        response = self.client.get(reverse('blog_detail', kwargs={'slug': self.published.slug}))
        self.assertEqual(response.status_code, 200)

    def test_blog_detail_returns_404_for_missing_slug(self):
        response = self.client.get(reverse('blog_detail', kwargs={'slug': 'missing-post'}))
        self.assertEqual(response.status_code, 404)

    def test_blog_detail_returns_404_for_unpublished_post(self):
        response = self.client.get(reverse('blog_detail', kwargs={'slug': self.draft.slug}))
        self.assertEqual(response.status_code, 404)

    # ── Draft preview: staff can open an unpublished post's page, nobody else can ──

    def staff_client(self):
        staff = get_user_model().objects.create_user(
            username='owner2', email='owner2@example.com', password='secret123', is_staff=True)
        self.client.force_login(staff)
        return self.client

    def test_staff_can_open_a_draft_and_it_is_marked_as_one(self):
        response = self.staff_client().get(reverse('blog_detail', kwargs={'slug': self.draft.slug}))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('<p>Hidden</p>', html)
        self.assertIn('tag--draft', html)

    def test_signed_in_user_who_is_not_staff_gets_404_for_a_draft(self):
        self.client.force_login(self.author)
        response = self.client.get(reverse('blog_detail', kwargs={'slug': self.draft.slug}))
        self.assertEqual(response.status_code, 404)

    def test_published_post_carries_no_draft_mark_even_for_staff(self):
        response = self.staff_client().get(reverse('blog_detail', kwargs={'slug': self.published.slug}))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('tag--draft', response.content.decode())

    def test_draft_stays_out_of_the_journal_list_for_staff_too(self):
        html = self.staff_client().get(reverse('blog_list')).content.decode()
        self.assertIn(self.published.slug, html)
        self.assertNotIn(self.draft.slug, html)

    def test_channel_share_is_offered_for_a_published_post_only(self):
        # the share endpoint refuses an unpublished post, so its button would only fail on a draft
        from unittest import mock
        info = {'shared': False, 'shared_at': None, 'channel_id': '-100'}
        target = 'interactions.notifications.channel_share.ChannelShareService.get_share_info'
        client = self.staff_client()
        with mock.patch(target, return_value=info):
            live = client.get(reverse('blog_detail', kwargs={'slug': self.published.slug}))
            draft = client.get(reverse('blog_detail', kwargs={'slug': self.draft.slug}))
        self.assertEqual(live.context['channel_share_info'], info)
        self.assertEqual(draft.status_code, 200)
        self.assertNotIn('channel_share_info', draft.context)


class PostApiPermissionsTest(TestCase):
    def setUp(self):
        user_model = get_user_model()
        author = user_model.objects.create_user(
            username='author3',
            email='author3@example.com',
            password='secret123',
        )
        Post.objects.create(
            title='Public API Post',
            slug='public-api-post',
            author=author,
            excerpt='Visible in API',
            content_rich='<p>Public</p>',
            is_published=True,
        )
        Post.objects.create(
            title='Draft API Post',
            slug='draft-api-post',
            author=author,
            excerpt='Should not be visible',
            content_rich='<p>Draft</p>',
            is_published=False,
        )

    def test_posts_list_is_public_and_filters_unpublished(self):
        response = self.client.get('/api/posts/')
        self.assertEqual(response.status_code, 200)

        payload = response.json()
        self.assertIn('results', payload)
        slugs = [item['slug'] for item in payload['results']]
        self.assertIn('public-api-post', slugs)
        self.assertNotIn('draft-api-post', slugs)


class PostStarfieldAndCoverTest(TestCase):
    """The post page: its own star motifs behind the text, the cover as the hero's backdrop."""

    def setUp(self):
        from blog.models import Category
        self.author = get_user_model().objects.create_user(
            username='author9', email='author9@example.com', password='secret123')
        self.category = Category.objects.create(name='Hackathon', slug='hackathon')

    def post(self, **fields):
        defaults = {'title': 'Plain story', 'slug': 'plain-story', 'author': self.author,
                    'content_rich': '<p>Body</p>', 'is_published': True}
        return Post.objects.create(**{**defaults, **fields})

    def shapes(self, post):
        import json
        import re
        html = self.client.get(reverse('blog_detail', args=[post.slug])).content.decode()
        match = re.search(r'<script id="sf-shapes" type="application/json">(.*?)</script>', html, re.S)
        self.assertIsNotNone(match, 'the page carries no star shapes')
        return json.loads(match.group(1)), html

    def test_chosen_motifs_come_in_order_and_other_tokens_are_drawn_as_words(self):
        from blog.star_motifs import MOTIFS
        shapes, html = self.shapes(self.post(star_motifs='trophy, K-LAB, bulb, trophy, 70'))
        self.assertEqual(shapes, [{'d': MOTIFS['trophy'][1]}, {'text': 'K-LAB'}, {'d': MOTIFS['bulb'][1]}, {'text': '70'}])
        self.assertIn('js/starfield.js', html)

    def test_an_empty_field_is_guessed_from_category_tags_and_title(self):
        from blog.star_motifs import MOTIFS
        shapes, _html = self.shapes(self.post(title='Flutter ilovamni ishga tushirdim', category=self.category))
        keys = [key for shape in shapes for key, (_label, path) in MOTIFS.items() if shape.get('d') == path]
        self.assertEqual(keys[:3], ['trophy', 'rocket', 'phone'])  # hackathon, "ishga tush", flutter

    def test_a_post_about_nothing_known_still_gets_three_shapes(self):
        shapes, _html = self.shapes(self.post(title='Zzz', slug='zzz'))
        self.assertEqual(len(shapes), 3)

    def test_every_motif_is_a_path_inside_the_24_box(self):
        import re

        from blog.star_motifs import MOTIFS
        for key, (label, path) in MOTIFS.items():
            with self.subTest(motif=key):
                self.assertTrue(label)
                self.assertRegex(path, r'^M[0-9MLHVCAZ .\-]+$')
                numbers = [float(n) for n in re.findall(r'-?\d+(?:\.\d+)?', path)]
                self.assertTrue(all(0 <= n <= 24 for n in numbers), numbers)

    def test_logos_are_filled_shapes_and_other_motifs_stay_outlines(self):
        from blog.star_motifs import FILLED, MOTIFS
        shapes, _html = self.shapes(self.post(star_motifs='durov, rocket, plane, uzexam'))
        self.assertEqual(shapes, [{'d': MOTIFS['durov'][1], 'fill': True}, {'d': MOTIFS['rocket'][1]},
                                  {'d': MOTIFS['plane'][1], 'fill': True}, {'d': MOTIFS['uzexam'][1], 'fill': True}])
        for key in FILLED:  # starfield.js fills the same path: an open sub-path would fill as a stray wedge
            with self.subTest(motif=key):
                self.assertEqual(MOTIFS[key][1].count('M'), MOTIFS[key][1].count('Z'))

    def test_text_marked_for_copying_keeps_its_mark_and_the_button_is_labelled_in_the_page_language(self):
        from django.utils import translation
        post = self.post(content_rich='<ul><li><strong>TON:</strong> <code class="copy">UQabc-123_x</code></li></ul>')
        for lang, label in (('xo', 'Nusxalash'), ('uz', 'Nusxalash'), ('ru', 'Скопировать'), ('en', 'Copy')):
            with self.subTest(lang=lang), translation.override(lang):
                html = self.client.get(reverse('blog_detail', args=[post.slug])).content.decode()
                self.assertIn('<code class="copy">UQabc-123_x</code>', html)  # the sanitizer keeps the class
                self.assertIn(f'data-copy-label="{label}"', html)
                self.assertIn('querySelectorAll("code.copy")', html)  # the script that adds the copy buttons

    def test_a_picture_with_a_caption_keeps_its_markup_and_opens_in_the_lightbox(self):
        from django.utils import translation
        figure = ('<figure><a href="/media/blog/x/shot.webp"><img src="/media/blog/x/shot.webp" alt="The app" '
                  'width="2200" height="1375" loading="lazy"></a><figcaption>What it shows.</figcaption></figure>')
        post = self.post(content_rich=figure)
        for lang, label in (('xo', 'Yopish'), ('uz', 'Yopish'), ('ru', 'Закрыть'), ('en', 'Close')):
            with self.subTest(lang=lang), translation.override(lang):
                html = self.client.get(reverse('blog_detail', args=[post.slug])).content.decode()
                self.assertIn(figure, html)  # the sanitizer keeps the link, the picture's size and the caption
                self.assertIn(f'data-close-label="{label}">', html)  # on the article: the lightbox's close button
                self.assertIn('querySelectorAll("figure > a")', html)  # the script that marks the links
                self.assertIn('js/lightbox.js', html)

    def test_the_cover_is_the_hero_backdrop_not_a_separate_picture(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        gif = (b'GIF87a\x01\x00\x01\x00\x80\x01\x00\x00\x00\x00ccc,\x00\x00'
               b'\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;')
        covered = self.post(featured_image=SimpleUploadedFile('cover.gif', gif, content_type='image/gif'))
        try:
            html = self.client.get(reverse('blog_detail', args=[covered.slug])).content.decode()
            self.assertIn('post-hero--cover', html)
            self.assertIn(f"--hero-cover: url('{covered.featured_image.url}')", html)
            self.assertIn(f'class="hero-view" data-lightbox data-full="{covered.featured_image.url}"', html)
            self.assertIn(f'<link rel="preload" as="image" href="{covered.featured_image.url}"', html)
            self.assertNotIn('case-media', html)
            self.assertNotIn('aurora--page', html)
        finally:
            covered.featured_image.delete(save=False)

    def test_the_hero_assembles_from_dust_when_the_page_opens(self):
        html = self.client.get(reverse('blog_detail', args=[self.post().slug])).content.decode()
        self.assertIn('<div class="container sf-wrap" data-dust-in>', html)
        self.assertIn('"dust-on", "dust-pending"', html)  # hidden until the script starts, shown anyway after a timeout
        self.assertLess(html.index('js/dust.js'), html.index('</head>'))

    def test_without_a_cover_the_hero_keeps_the_aurora(self):
        html = self.client.get(reverse('blog_detail', args=[self.post().slug])).content.decode()
        self.assertNotIn('post-hero--cover', html)
        self.assertNotIn('hero-view', html)
        self.assertIn('aurora--page', html)


class FloatingGiftsTest(TestCase):
    """Animated Telegram gifts behind a post (Post.floating_gifts, blog.floating_gifts)."""

    def setUp(self):
        self.author = get_user_model().objects.create_user(
            username='author10', email='author10@example.com', password='secret123')

    def page(self, **fields):
        post = Post.objects.create(**{'title': 'Letter', 'slug': 'letter', 'author': self.author,
                                      'content_rich': '<p>Body</p>', 'is_published': True, **fields})
        return self.client.get(reverse('blog_detail', args=[post.slug])).content.decode()

    def test_chosen_gifts_float_behind_the_post_in_the_chosen_order(self):
        html = self.page(floating_gifts='plush-pepe-x-ray, no-such-gift, Durov-Statuette, plush-pepe-x-ray')
        self.assertIn('<main class="gift-stage">', html)
        pepe = html.index('data-gift-src="/static/blog/gifts/plush-pepe-x-ray.json"')
        statuette = html.index('data-gift-src="/static/blog/gifts/durov-statuette.json"')
        self.assertLess(pepe, statuette)
        self.assertEqual(html.count('data-gift-src='), 2)  # the unknown key and the repeat are left out
        self.assertIn('blog/vendor/lottie_light_canvas.min.js', html)
        self.assertIn('js/floating-gifts.js', html)

    def test_gifts_alternate_sides_and_spread_down_the_screen(self):
        from blog.floating_gifts import GIFTS, MAX_GIFTS, gifts_for
        keys = list(GIFTS)
        self.assertGreater(len(keys), MAX_GIFTS)  # the list offers more than one post can hold
        placed = gifts_for(Post(floating_gifts=', '.join(keys)))
        self.assertEqual([g['key'] for g in placed], keys[:MAX_GIFTS])
        self.assertEqual([g['side'] for g in placed], ['right', 'left'] * (MAX_GIFTS // 2))
        for side in ('right', 'left'):
            tops = [g['top'] for g in placed if g['side'] == side]
            self.assertEqual(tops, sorted(set(tops)))                        # each lower than the one before
            self.assertTrue(all(b - a >= 20 for a, b in zip(tops, tops[1:])), tops)  # with room for a gift between
            self.assertLessEqual(tops[-1], 80)                               # and the last one still on screen
        alone = gifts_for(Post(floating_gifts=keys[0]))
        self.assertEqual((alone[0]['side'], alone[0]['top']), ('right', 43))  # a single gift sits mid-screen
        html = self.page(slug='two', floating_gifts=', '.join(keys[:2]))
        self.assertIn('class="gift-sky__item gift-sky__item--right" style="--gift-top: 43vh;"', html)
        self.assertIn('class="gift-sky__item gift-sky__item--left" style="--gift-top: 47vh;"', html)

    def test_a_post_without_gifts_loads_nothing_for_them(self):
        html = self.page()
        self.assertIn('<main>', html)
        for part in ('gift-sky', 'gift-stage', 'lottie_light_canvas', 'floating-gifts.js'):
            self.assertNotIn(part, html)

    def test_every_gift_is_a_self_contained_animation_of_the_gift_alone(self):
        import json

        from blog.floating_gifts import GIFTS
        from django.contrib.staticfiles import finders
        self.assertTrue(GIFTS)
        for key in GIFTS:
            with self.subTest(gift=key):
                path = finders.find(f'blog/gifts/{key}.json')
                self.assertIsNotNone(path, 'the animation file is missing')
                with open(path, encoding='utf-8') as fh:
                    data = json.load(fh)
                self.assertTrue(data['layers'] and data['w'] and data['h'] and data['fr'] and data['op'])
                # a backdrop or a pattern would paint a square over the page
                self.assertFalse({layer.get('nm') for layer in data['layers']} & {'Background', 'Pattern', 'Color Icon'})
                # nothing to fetch from elsewhere: the site's CSP only lets the page read its own files
                self.assertFalse([asset for asset in data.get('assets', []) if asset.get('p') or asset.get('u')])

    def test_the_admin_offers_a_chip_for_every_gift(self):
        from blog.admin import FloatingGiftsWidget, StarMotifsWidget
        from blog.floating_gifts import GIFTS
        html = FloatingGiftsWidget().render('floating_gifts', '', attrs={'id': 'id_floating_gifts'})
        for key in GIFTS:
            self.assertIn(f'data-motif="{key}"', html)
        self.assertIn('data-for="id_floating_gifts"', html)
        self.assertNotIn('data-motif="rocket"', html)
        self.assertIn('data-motif="rocket"', StarMotifsWidget().render('star_motifs', ''))  # the motifs keep theirs

