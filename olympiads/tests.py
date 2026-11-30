import importlib
from datetime import date, datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.apps import apps
from django.core.exceptions import ValidationError
from django.test import TestCase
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
