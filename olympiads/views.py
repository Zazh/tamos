from collections import defaultdict
from dataclasses import dataclass, field

from django.utils import timezone
from django.utils.dates import MONTHS
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.generic import TemplateView

from regions.models import Region

from .models import SCHOOL_YEAR_MONTHS, Olympiad, current_school_year


@dataclass
class MonthSection:
    key: str            # data-month у строк и value в фильтре «Месяц»: '1'…'12' | 'year'
    label: str          # «Декабрь 2026» · «В течение года»
    olympiads: list = field(default_factory=list)
    is_current: bool = False
    is_past: bool = False


class OlympiadListView(TemplateView):
    """Раздел «Олимпиады и конкурсы»: календарь текущего учебного года региона.

    Порядок секций (Р-3, изм. 2026-11-30): текущий месяц → … → август → «в течение
    года», затем «Прошедшие месяцы»: сентябрь → предыдущий месяц. Фильтры — на клиенте.
    Запросов два: олимпиады с новостью (JOIN) + итоги (prefetch).
    """

    template_name = 'olympiads/list.html'

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        region = self.request.region
        today = timezone.localdate()
        school_year = current_school_year(today)
        olympiads = list(
            Olympiad.objects
            .filter(region=region, school_year=school_year, is_published=True)
            .select_related('news')
            .prefetch_related('results')
        )

        by_month = defaultdict(list)
        for olympiad in olympiads:
            by_month[olympiad.month].append(olympiad)

        def section(month, **flags):
            year = school_year if month >= 9 else school_year + 1
            return MonthSection(key=str(month), label=f'{MONTHS[month]} {year}',
                                olympiads=by_month[month], **flags)

        cur = SCHOOL_YEAR_MONTHS.index(today.month)
        upcoming = [section(m, is_current=(m == today.month))
                    for m in SCHOOL_YEAR_MONTHS[cur:] if by_month[m]]
        if by_month[None]:
            upcoming.append(MonthSection(key='year', label=_('В течение года'),
                                         olympiads=by_month[None]))
        past = [section(m, is_past=True) for m in SCHOOL_YEAR_MONTHS[:cur] if by_month[m]]

        present_levels = {o.level for o in olympiads}
        longest = max((len(s.olympiads) for s in upcoming + past), default=0)
        ctx.update({
            'school_year_label': f'{school_year}–{school_year + 1}',
            'olympiads': olympiads,
            'upcoming_sections': upcoming,
            'past_sections': past,
            'month_options': [(s.key, s.label) for s in upcoming + past],
            'level_options': [(v, label) for v, label in Olympiad.Level.choices
                              if v in present_levels],
            # Подписи счётчика месяца для фильтров на клиенте: {n: «n событий»}.
            'count_labels': {n: self.count_label(n) for n in range(longest + 1)},
            'fallback_region': None if olympiads else self.fallback_region(region),
        })
        return ctx

    @staticmethod
    def count_label(n):
        return ngettext('%(n)s событие', '%(n)s событий', n) % {'n': n}

    @staticmethod
    def fallback_region(region):
        """Пустое состояние (Р-9): ссылка на календарь региона по умолчанию."""
        return Region.objects.filter(is_default=True, is_active=True).exclude(pk=region.pk).first()
