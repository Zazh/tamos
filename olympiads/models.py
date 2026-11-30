import calendar
from collections import Counter
from datetime import date

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.dates import MONTHS
from django.utils.formats import date_format
from django.utils.translation import gettext_lazy as _

from .validators import validate_student_name

# Месяцы учебного года: сентябрь → август.
SCHOOL_YEAR_MONTHS = (9, 10, 11, 12, 1, 2, 3, 4, 5, 6, 7, 8)
MONTH_CHOICES = [(m, MONTHS[m]) for m in SCHOOL_YEAR_MONTHS]

# Ключ алфавитной сортировки: казахская буква — сразу после своей базовой, как в
# `localeCompare` макета («Қазақ тілі» — после «Казахский язык», а не после «Я»).
_COLLATE = str.maketrans({
    'ә': 'а￿', 'ғ': 'г￿', 'ё': 'е￿', 'і': 'и￿', 'қ': 'к￿',
    'ң': 'н￿', 'ө': 'о￿', 'ү': 'у￾', 'ұ': 'у￿', 'һ': 'х￿',
})


def collate_key(value: str) -> str:
    return (value or '').lower().translate(_COLLATE)


def school_year_of(d: date) -> int:
    """Учебный год — год его сентября: 2026 = «2026–2027». С 1 сентября — новый год."""
    return d.year if d.month >= 9 else d.year - 1


def current_school_year(today: date | None = None) -> int:
    return school_year_of(today or timezone.localdate())


class Olympiad(models.Model):
    """Олимпиада или конкурс календаря учебного года. Region-scoped (Р-9).

    Точная дата известна не у всех записей (Р-3): тогда задан только `month`,
    пустой `month` — «в течение года». При заданной `date_start` месяц и учебный
    год модель выставляет сама (`save`).
    """

    class Level(models.TextChoices):
        SCHOOL = 'school', _('Школьный')
        DISTRICT = 'district', _('Районный')
        CITY = 'city', _('Городской')
        REPUBLIC = 'republic', _('Республиканский')
        INTERNATIONAL = 'international', _('Международный')

    class Status(models.TextChoices):
        RESULTS = 'results', _('Есть итоги')
        AWAITING = 'awaiting', _('Ожидаем итоги')
        UPCOMING = 'upcoming', _('Предстоит')
        PAST = 'past', _('Прошло')

    region = models.ForeignKey(
        'regions.Region',
        verbose_name='Регион',
        on_delete=models.PROTECT,
        related_name='olympiads',
    )
    title = models.CharField('Название', max_length=400, blank=True)
    level = models.CharField('Уровень', max_length=20, choices=Level.choices,
                             default=Level.CITY)

    school_year = models.PositiveSmallIntegerField(
        'Учебный год',
        default=current_school_year,
        help_text='Год сентября: 2026 = «2026–2027». При заданной дате начала — из неё.',
    )
    month = models.PositiveSmallIntegerField(
        'Месяц',
        choices=MONTH_CHOICES,
        null=True,
        blank=True,
        help_text='Пусто — «в течение года». При заданной дате начала — из неё.',
    )
    date_start = models.DateField('Дата начала', null=True, blank=True)
    date_end = models.DateField(
        'Дата окончания',
        null=True,
        blank=True,
        help_text='Только для событий в несколько дней.',
    )

    participates = models.BooleanField('Space School участвует', default=False)
    news = models.ForeignKey(
        'events.Event',
        verbose_name='Новость',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='olympiads',
        help_text='Новость своего региона: на её странице появится блок результатов.',
    )

    is_published = models.BooleanField('Опубликовано', default=True, db_index=True)
    order = models.PositiveSmallIntegerField(
        'Порядок',
        default=0,
        help_text='Порядок внутри месяца у записей без даты.',
    )
    created_at = models.DateTimeField('Создано', auto_now_add=True)
    updated_at = models.DateTimeField('Обновлено', auto_now=True)

    class Meta:
        verbose_name = 'Олимпиада'
        verbose_name_plural = 'Олимпиады'
        ordering = ['school_year', 'date_start', 'order', 'pk']

    def __str__(self):
        return self.title or f'Olympiad #{self.pk}'

    def save(self, *args, **kwargs):
        if self.date_start:
            self.month = self.date_start.month
            self.school_year = school_year_of(self.date_start)
        super().save(*args, **kwargs)

    def clean(self):
        errors = {}
        if self.date_end and not self.date_start:
            errors['date_end'] = 'Дата окончания задаётся вместе с датой начала.'
        elif self.date_end and self.date_end < self.date_start:
            errors['date_end'] = 'Дата окончания раньше даты начала.'
        if self.news_id and self.region_id and self.news.region_id != self.region_id:
            errors['news'] = 'Новость другого региона: привязать можно только новость своего региона.'
        if errors:
            raise ValidationError(errors)

    # ── Календарь и статусы ──────────────────────────────────────────────
    @property
    def month_year(self) -> int | None:
        """Календарный год месяца записи внутри учебного года."""
        if self.month is None:
            return None
        return self.school_year if self.month >= 9 else self.school_year + 1

    def is_past_on(self, today: date) -> bool:
        end = self.date_end or self.date_start
        if end:
            return end < today
        if self.month is None:  # «в течение года»
            return False
        year = self.month_year
        return today > date(year, self.month, calendar.monthrange(year, self.month)[1])

    @property
    def is_past(self) -> bool:
        return self.is_past_on(timezone.localdate())

    @property
    def has_results(self) -> bool:
        # .all() — чтобы работал prefetch_related('results') на странице раздела.
        return bool(self.results.all())

    @property
    def results_sorted(self) -> list:
        """Итоги для вывода: награда → класс → предмет (макет); из prefetch-кэша."""
        return sorted(self.results.all(),
                      key=lambda r: (r.award, r.grade or 99,
                                     collate_key(r.subject), collate_key(r.student)))

    @property
    def award_summary(self) -> list:
        """Сводка наград для блока в новости: [(Award, число), …] по рангу."""
        counts = Counter(r.award for r in self.results.all())
        return [(OlympiadResult.Award(award), n) for award, n in sorted(counts.items())]

    @property
    def status(self) -> str:
        """Р-6: итоги · ожидаем итоги (школа участвовала, прошло) · предстоит · прошло."""
        if self.has_results:
            return self.Status.RESULTS
        if self.is_past:
            return self.Status.AWAITING if self.participates else self.Status.PAST
        return self.Status.UPCOMING

    @property
    def date_display(self) -> str:
        """«2 октября» · «21–22 ноября» · «30 ноября – 1 декабря»; без даты — пусто."""
        start, end = self.date_start, self.date_end or self.date_start
        if start is None:
            return ''
        if start == end:
            return date_format(start, 'j E')
        if (start.year, start.month) == (end.year, end.month):
            return f'{start.day}–{date_format(end, "j E")}'
        return f'{date_format(start, "j E")} – {date_format(end, "j E")}'

    @property
    def date_day_display(self) -> str:
        """Число в колонке даты: «2» или «21–22»; без даты — пусто (иконка)."""
        start, end = self.date_start, self.date_end or self.date_start
        if start is None:
            return ''
        return str(start.day) if start == end else f'{start.day}–{end.day}'

    @property
    def date_month_display(self) -> str:
        """Месяц под числом: «ноя»; диапазон через границу месяца — «ноя–дек»."""
        start, end = self.date_start, self.date_end or self.date_start
        if start is None:
            return ''
        if (start.year, start.month) == (end.year, end.month):
            return date_format(start, 'b')
        return f'{date_format(start, "b")}–{date_format(end, "b")}'


class OlympiadResult(models.Model):
    """Строка итога (Р-6): только I/II/III место, диплом, грамота, сертификат."""

    class Award(models.IntegerChoices):
        # Значение = ранг: порядок вывода итогов — по нему.
        PLACE_1 = 1, _('I место')
        PLACE_2 = 2, _('II место')
        PLACE_3 = 3, _('III место')
        DIPLOMA = 4, _('Диплом')
        GRAMOTA = 5, _('Грамота')
        CERTIFICATE = 6, _('Сертификат')

    olympiad = models.ForeignKey(
        Olympiad,
        verbose_name='Олимпиада',
        on_delete=models.CASCADE,
        related_name='results',
    )
    student = models.CharField(
        'Ученик',
        max_length=60,
        validators=[validate_student_name],
        help_text='Только «Имя Ф.»: имя и первая буква фамилии с точкой.',
    )
    grade = models.PositiveSmallIntegerField(
        'Класс',
        null=True,
        blank=True,
        choices=[(n, str(n)) for n in range(1, 12)],
    )
    subject = models.CharField('Предмет', max_length=160, blank=True)
    award = models.PositiveSmallIntegerField('Награда', choices=Award.choices)
    mentor = models.CharField('Наставник', max_length=200, blank=True)
    order = models.PositiveSmallIntegerField('Порядок', default=0)

    class Meta:
        verbose_name = 'Результат'
        verbose_name_plural = 'Результаты'
        ordering = ['award', 'order', 'pk']

    def __str__(self):
        return f'{self.student} — {self.get_award_display()}'
