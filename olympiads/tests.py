import importlib
from datetime import date, datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone, translation

from events.models import Event
from regions.models import Region

from .models import Olympiad, OlympiadResult, current_school_year, school_year_of
from .validators import validate_student_name

# meta.counts датасета OL-01 (memory/backlog/olympiads/block-1-mockup/olympiads-2026-27.json).
SEED_OLYMPIADS = 125
SEED_RESULTS = 107
# Без казахского названия: 19 записей только из реестра + июльская ad-07-01 (KK-страница
# календаря называет другой турнир — Handoff блока 1).
SEED_WITHOUT_KK = 20

ALMATY = ZoneInfo('Asia/Almaty')
# «Сегодня» тестов — середина декабря учебного года 2026–2027 (сид привязан к нему).
TODAY = datetime(2026, 12, 15, 12, 0, tzinfo=ALMATY)


def at(dt):
    return mock.patch('django.utils.timezone.now', return_value=dt)


class OlympiadModelTests(TestCase):
    """OL-03: учебный год, статусы, дата, валидатор Р-5, clean(), порядок итогов."""

    @classmethod
    def setUpTestData(cls):
        cls.astana = Region.objects.get(slug='astana')
        cls.aktau = Region.objects.get(slug='aktau')

    def make(self, **kw):
        kw.setdefault('region', self.astana)
        kw.setdefault('title', 'Тестовая олимпиада')
        kw.setdefault('school_year', 2026)
        return Olympiad.objects.create(**kw)

    # ── Учебный год ──────────────────────────────────────────────────────
    def test_month_and_school_year_from_date_start(self):
        autumn = self.make(date_start=date(2026, 10, 2), month=None, school_year=2000)
        self.assertEqual((autumn.month, autumn.school_year), (10, 2026))
        winter = self.make(date_start=date(2027, 1, 15))
        self.assertEqual((winter.month, winter.school_year), (1, 2026))

    def test_current_school_year_switches_on_sept_1(self):
        self.assertEqual(current_school_year(date(2027, 8, 31)), 2026)
        self.assertEqual(current_school_year(date(2027, 9, 1)), 2027)

    # ── Статусы и «прошло» ───────────────────────────────────────────────
    def test_status_on_dec_15(self):
        with_result = self.make(date_start=date(2026, 11, 21), participates=True)
        OlympiadResult.objects.create(olympiad=with_result, student='Иван И.',
                                      award=OlympiadResult.Award.PLACE_1)
        awaiting = self.make(date_start=date(2026, 11, 21), participates=True)
        upcoming = self.make(date_start=date(2026, 12, 26), participates=True)
        past = self.make(month=11, participates=False)
        with at(TODAY):
            self.assertEqual(with_result.status, Olympiad.Status.RESULTS)
            self.assertEqual(awaiting.status, Olympiad.Status.AWAITING)
            self.assertEqual(upcoming.status, Olympiad.Status.UPCOMING)
            self.assertEqual(past.status, Olympiad.Status.PAST)

    def test_month_only_is_past_after_month_ends(self):
        december = self.make(month=12)
        with at(TODAY):
            self.assertFalse(december.is_past)
        with at(datetime(2026, 12, 31, 23, 0, tzinfo=ALMATY)):
            self.assertFalse(december.is_past)  # последний день месяца — ещё не прошло
        with at(datetime(2027, 1, 2, 12, 0, tzinfo=ALMATY)):
            self.assertTrue(december.is_past)

    def test_whole_year_never_past(self):
        whole_year = self.make(month=None)
        with at(datetime(2027, 8, 31, 12, 0, tzinfo=ALMATY)):
            self.assertFalse(whole_year.is_past)

    def test_past_by_almaty_midnight_not_utc(self):
        # 00:30 по Алматы = 19:30 UTC предыдущего дня: «сегодня» — по Алматы (USE_TZ).
        single = self.make(date_start=date(2026, 12, 15))
        december = self.make(month=12)
        with at(datetime(2026, 12, 15, 23, 30, tzinfo=ALMATY)):
            self.assertFalse(single.is_past)  # день события — ещё не прошло
        with at(datetime(2026, 12, 16, 0, 30, tzinfo=ALMATY)):
            self.assertTrue(single.is_past)
        with at(datetime(2027, 1, 1, 0, 30, tzinfo=ALMATY)):
            self.assertTrue(december.is_past)

    def test_range_past_by_date_end(self):
        ranged = self.make(date_start=date(2026, 12, 14), date_end=date(2026, 12, 16))
        with at(TODAY):
            self.assertFalse(ranged.is_past)
        with at(datetime(2026, 12, 17, 9, 0, tzinfo=ALMATY)):
            self.assertTrue(ranged.is_past)

    # ── Дата для вывода ──────────────────────────────────────────────────
    def test_date_display(self):
        single = self.make(date_start=date(2026, 10, 2))
        ranged = self.make(date_start=date(2026, 11, 21), date_end=date(2026, 11, 22))
        month_only = self.make(month=12)
        with translation.override('ru'):
            self.assertEqual(single.date_display, '2 октября')
            self.assertEqual(ranged.date_display, '21–22 ноября')
            self.assertEqual(month_only.date_display, '')
        self.assertEqual(single.date_day_display, '2')
        self.assertEqual(ranged.date_day_display, '21–22')
        self.assertEqual(month_only.date_day_display, '')

    def test_date_column_month_for_cross_month_range(self):
        ranged = self.make(date_start=date(2026, 11, 30), date_end=date(2026, 12, 1))
        same = self.make(date_start=date(2026, 11, 21), date_end=date(2026, 11, 22))
        with translation.override('ru'):
            self.assertEqual(ranged.date_day_display, '30–1')
            self.assertEqual(ranged.date_month_display, 'ноя–дек')
            self.assertEqual(same.date_month_display, 'ноя')
            self.assertEqual(ranged.date_display, '30 ноября – 1 декабря')

    # ── Валидатор Р-5 ────────────────────────────────────────────────────
    def test_student_validator(self):
        for ok in ('Иван И.', 'Анна-Мария К.', 'Әлем Ұ.'):
            validate_student_name(ok)
        for bad in ('Иванов Иван', 'Иван Иванов', 'Иван И', 'Иван И. 5 класс', 'Иван и.',
                    'Иван Иванович И.', ''):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                validate_student_name(bad)

    def test_result_full_clean_rejects_full_name(self):
        olympiad = self.make(month=10)
        result = OlympiadResult(olympiad=olympiad, student='Иванов Иван',
                                award=OlympiadResult.Award.PLACE_1)
        with self.assertRaises(ValidationError) as ctx:
            result.full_clean()
        self.assertIn('student', ctx.exception.message_dict)

    # ── clean(): новость и даты ──────────────────────────────────────────
    def _event(self, region, slug):
        return Event.objects.create(region=region, slug=slug, title='Новость', content='x',
                                    published_at=timezone.now())

    def test_clean_rejects_news_of_other_region(self):
        olympiad = self.make(month=10, news=self._event(self.aktau, 'ol-aktau'))
        with self.assertRaises(ValidationError) as ctx:
            olympiad.clean()
        self.assertIn('news', ctx.exception.message_dict)

    def test_clean_accepts_news_of_own_region(self):
        olympiad = self.make(month=10, news=self._event(self.astana, 'ol-astana'))
        olympiad.clean()

    def test_clean_dates(self):
        no_start = Olympiad(region=self.astana, school_year=2026, date_end=date(2026, 10, 2))
        reversed_range = Olympiad(region=self.astana, school_year=2026,
                                  date_start=date(2026, 10, 5), date_end=date(2026, 10, 2))
        for olympiad in (no_start, reversed_range):
            with self.subTest(olympiad=olympiad), self.assertRaises(ValidationError) as ctx:
                olympiad.clean()
            self.assertIn('date_end', ctx.exception.message_dict)

    # ── Порядок итогов ───────────────────────────────────────────────────
    def test_results_ordered_by_award_rank(self):
        olympiad = self.make(month=10)
        Award = OlympiadResult.Award
        for student, award in (('Иван И.', Award.CERTIFICATE), ('Пётр П.', Award.PLACE_3),
                               ('Анна А.', Award.PLACE_1), ('Мария М.', Award.GRAMOTA)):
            OlympiadResult.objects.create(olympiad=olympiad, student=student, award=award)
        self.assertEqual(
            [r.award for r in olympiad.results.all()],
            [Award.PLACE_1, Award.PLACE_3, Award.GRAMOTA, Award.CERTIFICATE],
        )

    def test_results_sorted_kazakh_letters_after_base(self):
        # Макет сортирует предметы localeCompare: «Қ…» — сразу после «К…», не после «Я».
        olympiad = self.make(month=10)
        for subject in ('Русский язык', 'Математика', 'Қазақ тілі', 'Казахский язык', 'Әдебиет'):
            OlympiadResult.objects.create(olympiad=olympiad, student='Иван И.', grade=5,
                                          subject=subject, award=OlympiadResult.Award.PLACE_1)
        self.assertEqual(
            [r.subject for r in olympiad.results_sorted],
            ['Әдебиет', 'Казахский язык', 'Қазақ тілі', 'Математика', 'Русский язык'],
        )


class SeedMigrationTests(TestCase):
    """OL-04: сид Астаны 2026–2027 (olympiads/0002) — тестовая БД накатывает его сама."""

    def astana_olympiads(self):
        return Olympiad.objects.filter(region__slug='astana', school_year=2026)

    def test_counts_match_dataset(self):
        self.assertEqual(self.astana_olympiads().count(), SEED_OLYMPIADS)
        self.assertEqual(
            OlympiadResult.objects.filter(olympiad__region__slug='astana').count(), SEED_RESULTS)
        self.assertFalse(Olympiad.objects.filter(region__slug='aktau').exists())

    def test_students_pass_r5_validator(self):
        for student in OlympiadResult.objects.values_list('student', flat=True):
            validate_student_name(student)

    def test_month_and_year_agree_with_date(self):
        for o in self.astana_olympiads().exclude(date_start=None):
            self.assertEqual((o.month, o.school_year),
                             (o.date_start.month, school_year_of(o.date_start)), o.title_ru)

    def test_titles_without_kk_fall_back_to_ru(self):
        without_kk = [o for o in self.astana_olympiads() if not o.title_kk]
        self.assertEqual(len(without_kk), SEED_WITHOUT_KK)
        with translation.override('kk'):
            for o in without_kk:
                self.assertEqual(o.title, o.title_ru)
            calendar = self.astana_olympiads().exclude(title_kk=None).exclude(title_kk='').first()
            self.assertEqual(calendar.title, calendar.title_kk)

    def test_seed_is_idempotent(self):
        seed = importlib.import_module('olympiads.migrations.0002_seed_2026_27').seed
        seed(apps, None)
        self.assertEqual(self.astana_olympiads().count(), SEED_OLYMPIADS)
        self.assertEqual(OlympiadResult.objects.count(), SEED_RESULTS)


class OlympiadListPageTests(TestCase):
    """OL-05: /<lang>/<region>/olympiads/ — порядок месяцев, итоги, пустое состояние, запросы."""

    URL = '/ru/astana/olympiads/'

    @classmethod
    def setUpTestData(cls):
        cls.astana = Region.objects.get(slug='astana')

    def get(self, url=URL, now=TODAY):
        with at(now):
            return self.client.get(url)

    def test_languages_200(self):
        for lang in ('ru', 'kk', 'en'):
            with self.subTest(lang=lang):
                self.assertEqual(self.get(f'/{lang}/astana/olympiads/').status_code, 200)

    def test_month_order_current_first_past_last(self):
        resp = self.get()
        upcoming = [s.key for s in resp.context['upcoming_sections']]
        past = resp.context['past_sections']
        self.assertEqual(upcoming[0], '12')
        self.assertTrue(resp.context['upcoming_sections'][0].is_current)
        self.assertEqual(upcoming[-1], 'year')
        self.assertEqual([s.key for s in past], ['9', '10', '11'])
        self.assertTrue(all(s.is_past for s in past))
        html = resp.content.decode()
        self.assertLess(html.index('id="m-12"'), html.index('id="m-year"'))
        self.assertLess(html.index('id="m-year"'), html.index('Прошедшие месяцы'))
        self.assertLess(html.index('Прошедшие месяцы'), html.index('id="m-9"'))

    def test_all_results_rendered_expanded(self):
        html = self.get().content.decode()
        self.assertEqual(html.count('class="olympiad-result"'), SEED_RESULTS)
        self.assertEqual(html.count('data-olympiad '), SEED_OLYMPIADS)

    def test_aktau_empty_state(self):
        resp = self.get('/ru/aktau/olympiads/')
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertNotIn('data-olympiad', html)
        self.assertIn('Календарь олимпиад для', html)
        self.assertIn('href="/ru/astana/olympiads/"', html)

    def test_draft_hidden(self):
        olympiad = Olympiad.objects.create(region=self.astana, title='Черновик ОЛ-05',
                                           school_year=2026, month=12, is_published=False)
        self.assertNotIn(f'id="o-{olympiad.pk}"', self.get().content.decode())

    def test_new_school_year_hides_previous(self):
        resp = self.get(now=datetime(2027, 9, 2, 12, 0, tzinfo=ALMATY))
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('data-olympiad', resp.content.decode())
        self.assertIn('Календарь 2027–2028', resp.content.decode())

    def test_school_year_switches_at_almaty_midnight(self):
        # 31.08 23:30 по Алматы — ещё 2026–2027; 01.09 00:30 (= 31.08 по UTC) — уже 2027–2028.
        late = self.get(now=datetime(2027, 8, 31, 23, 30, tzinfo=ALMATY)).content.decode()
        self.assertIn('Календарь 2026–2027', late)
        early = self.get(now=datetime(2027, 9, 1, 0, 30, tzinfo=ALMATY)).content.decode()
        self.assertIn('Календарь 2027–2028', early)

    def test_kk_titles_calendar_kazakh_registry_russian(self):
        calendar = Olympiad.objects.filter(region=self.astana).exclude(title_kk=None).exclude(title_kk='').first()
        registry = Olympiad.objects.filter(region=self.astana, title_kk=None).first()
        html = self.get('/kk/astana/olympiads/').content.decode()
        self.assertIn(calendar.title_kk, html)
        self.assertIn(registry.title_ru, html)

    def test_news_link_only_for_published_news(self):
        olympiad = Olympiad.objects.filter(region=self.astana, results__isnull=False).first()
        news = Event.objects.create(region=self.astana, slug='ol-05-news', title='Новость',
                                    content='x', published_at=TODAY)
        olympiad.news = news
        olympiad.save()
        link = 'href="/ru/astana/events/ol-05-news/"'
        self.assertIn(link, self.get().content.decode())
        news.is_published = False
        news.save()
        self.assertNotIn(link, self.get().content.decode())

    def test_query_count_does_not_grow(self):
        def count():
            with CaptureQueriesContext(connection) as ctx:
                self.get()
            return len(ctx.captured_queries)

        before = count()
        for n in range(5):
            extra = Olympiad.objects.create(region=self.astana, title=f'Доп. {n}',
                                            school_year=2026, month=12, participates=True)
            OlympiadResult.objects.create(olympiad=extra, student='Иван И.',
                                          award=OlympiadResult.Award.PLACE_1)
        self.assertEqual(count(), before)


class NavigationTests(TestCase):
    """OL-06: «Олимпиады и конкурсы» — первый пункт «Жизни школы» (navigation/0012)."""

    def first_item(self):
        from navigation.models import NavItem
        return (NavItem.objects.filter(section__slug='school-life', is_published=True)
                .order_by('order', 'pk').first())

    def test_first_in_school_life(self):
        self.assertEqual(self.first_item().slug, 'olympiads')
        with at(TODAY):
            html = self.client.get('/ru/astana/').content.decode()
        self.assertLess(html.index('href="/ru/astana/olympiads/"'), html.index('href="/ru/astana/events/"'))

    def test_kk_label(self):
        with at(TODAY):
            html = self.client.get('/kk/astana/').content.decode()
        self.assertIn('Олимпиадалар мен байқаулар', html)

    def test_migration_keeps_first_when_order_shifted(self):
        from navigation.models import NavItem
        NavItem.objects.filter(slug='events').update(order=0)
        migration = importlib.import_module('navigation.migrations.0012_add_olympiads_nav')
        migration.add_item(apps, None)
        self.assertEqual(self.first_item().slug, 'olympiads')
        self.assertEqual(NavItem.objects.get(slug='events').order, 1)
