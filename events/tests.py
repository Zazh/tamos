from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.utils import timezone

from eventlandings.models import EventLanding, EventLandingDay
from regions.models import Region

from .models import Event

ALMATY = ZoneInfo('Asia/Almaty')
NOW = datetime(2026, 11, 1, 12, 0, tzinfo=ALMATY)


class MixedFeedTests(TestCase):
    """EF-07: /events/ — новости (seed events/0002) + лендинги (EF-04) одной лентой."""

    def _get(self, url='/ru/astana/events/'):
        with mock.patch('django.utils.timezone.now', return_value=NOW):
            return self.client.get(url)

    def test_astana_mixed_sorted_desc(self):
        resp = self._get()
        self.assertEqual(resp.status_code, 200)
        items = list(resp.context['items'])
        kinds = [i.kind for i in items]
        self.assertIn('landing', kinds)
        self.assertIn('news', kinds)
        slugs = [i.obj.slug for i in items if i.kind == 'landing']
        self.assertNotIn('skills-xxi', slugs)  # черновик
        self.assertEqual(slugs[:2], ['cambridge-programme-leader', 'cambridge-day'])
        dts = [i.sort_dt for i in items]
        self.assertEqual(dts, sorted(dts, reverse=True))
        html = resp.content.decode()
        self.assertIn('href="/ru/astana/event/cambridge-day/" class="article-card__link"', html)
        self.assertNotIn('program-card--event', html)  # лендинг — базовой карточкой, без цены
        self.assertNotIn('50\xa0000', html)

    def test_aktau_only_news(self):
        items = list(self._get('/ru/aktau/events/').context['items'])
        self.assertTrue(items)
        self.assertEqual({i.kind for i in items}, {'news'})

    def test_landing_without_days_hidden(self):
        astana = Region.objects.get(slug='astana')
        EventLanding.objects.create(region=astana, slug='no-days', title='Без дней', is_published=True)
        slugs = [i.obj.slug for i in self._get().context['items'] if i.kind == 'landing']
        self.assertNotIn('no-days', slugs)

    def test_past_badge(self):
        with mock.patch('django.utils.timezone.now',
                        return_value=datetime(2026, 11, 15, 12, 0, tzinfo=ALMATY)):
            html = self.client.get('/ru/astana/events/').content.decode()
        self.assertIn('Состоялось', html)

    def test_pagination(self):
        astana = Region.objects.get(slug='astana')
        base = timezone.now() - timedelta(days=400)
        for n in range(10):
            Event.objects.create(region=astana, slug=f'ef07-{n}', title=f'N{n}', content='x',
                                 published_at=base + timedelta(days=n))
        resp = self._get()
        self.assertTrue(resp.context['page_obj'].has_next())
        self.assertEqual(self._get('/ru/astana/events/?page=2').status_code, 200)


class NewsOlympiadResultsTests(TestCase):
    """OL-06: блок «Результаты олимпиады» на странице новости (Р-2)."""

    @classmethod
    def setUpTestData(cls):
        from olympiads.models import Olympiad, OlympiadResult
        cls.Olympiad, cls.OlympiadResult = Olympiad, OlympiadResult
        cls.astana = Region.objects.get(slug='astana')
        cls.news = Event.objects.create(region=cls.astana, slug='ol-06-news', title='Итоги',
                                        content='<p>Текст</p>', published_at=NOW)
        cls.olympiad = Olympiad.objects.create(region=cls.astana, title='Олимпиада ОЛ-06',
                                               school_year=2026, month=11, participates=True,
                                               news=cls.news)
        for n, (student, award) in enumerate((('Иван И.', 6), ('Анна А.', 1), ('Пётр П.', 2))):
            OlympiadResult.objects.create(olympiad=cls.olympiad, student=student, award=award,
                                          grade=5, subject='Математика', mentor='Наставник Н. Н.',
                                          order=n)

    URL = '/ru/astana/events/ol-06-news/'

    def _html(self, url=URL):
        with mock.patch('django.utils.timezone.now', return_value=NOW):
            return self.client.get(url).content.decode()

    def test_block_with_results_and_anchor(self):
        html = self._html()
        self.assertIn('Результаты олимпиады', html)
        self.assertIn('Олимпиада ОЛ-06', html)
        self.assertEqual(html.count('class="olympiad-result"'), 3)
        self.assertLess(html.index('Анна А.'), html.index('Пётр П.'))  # I место раньше II
        self.assertIn(f'href="/ru/astana/olympiads/#o-{self.olympiad.pk}"', html)
        self.assertIn('I место · 1', html)
        self.assertNotIn('Наставник Н. Н.', html)  # в новости без наставника (макет)

    def test_no_block_without_link(self):
        other = Event.objects.create(region=self.astana, slug='ol-06-plain', title='Без олимпиады',
                                     content='x', published_at=NOW)
        self.assertNotIn('Результаты олимпиады', self._html(f'/ru/astana/events/{other.slug}/'))

    def test_no_block_for_draft_olympiad(self):
        self.Olympiad.objects.filter(pk=self.olympiad.pk).update(is_published=False)
        self.assertNotIn('Результаты олимпиады', self._html())

    def test_query_count_does_not_depend_on_results(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def count():
            with CaptureQueriesContext(connection) as ctx:
                self._html()
            return len(ctx.captured_queries)

        before = count()
        for n in range(10):
            self.OlympiadResult.objects.create(olympiad=self.olympiad, student='Мария М.', award=3)
        self.assertEqual(count(), before)
