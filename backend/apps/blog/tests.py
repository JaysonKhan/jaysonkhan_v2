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
