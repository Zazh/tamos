"""Олимпиады и конкурсы (`olympiads`): список / create / edit / delete (Р-7).

Канон — раздел «Мероприятия» (eventlandings): lazy-draft, region-scope на каждом
объектном эндпоинте, форма + inline-formset итогов в одной транзакции, ошибки
formset'а списком сверху. Строки итогов — компактные, как слоты группы активностей
(`boSlotFormset`). Перевода и SEO нет (Р-8; своей страницы у олимпиады нет).
"""

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, Q, When
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.text import Truncator
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from olympiads.models import Olympiad, current_school_year
from regions.models import Region

from ...forms import OLYMPIAD_FORM_ID, OlympiadEditForm, OlympiadResultFormSet, TRANSLATION_LANGS
from ...shortcuts import backoffice_required, region_scoped, render_backoffice
from .._common import get_for_user_or_404, make_published_chips
from .eventlandings import _formset_errors


OLYMPIADS_PER_PAGE = 20

# Месяцы учебного года: сентябрь → август, «в течение года» — в конце года.
MONTH_RANK = Case(
    When(month__isnull=True, then=12),
    When(month__gte=9, then=F('month') - 9),
    default=F('month') + 3,
    output_field=IntegerField(),
)


def _get_olympiad_for_user(request, pk):
    return get_for_user_or_404(Olympiad.objects.select_related('region'), request, pk)


def _site_url(olympiad):
    """Строка олимпиады в календаре раздела её региона (якорь `#o-<pk>`)."""
    url = reverse('olympiads:list', kwargs={'region_slug': olympiad.region.slug})
    return f'{url}#o-{olympiad.pk}'


@never_cache
@backoffice_required
def content_olympiads_list(request):
    base_qs = region_scoped(
        Olympiad.objects.select_related('region').annotate(results_count=Count('results')),
        request.user,
    )

    region_slug = request.GET.get('region', '').strip()
    q = request.GET.get('q', '').strip()
    participates = request.GET.get('participates', '').strip()

    pre_status_qs = base_qs
    if region_slug and request.user.is_superuser:
        pre_status_qs = pre_status_qs.filter(region__slug=region_slug)
    if q:
        pre_status_qs = pre_status_qs.filter(Q(title__icontains=q))
    if participates in ('1', '0'):
        pre_status_qs = pre_status_qs.filter(participates=participates == '1')

    status_counts = {
        'all': pre_status_qs.count(),
        'published': pre_status_qs.filter(is_published=True).count(),
        'draft': pre_status_qs.filter(is_published=False).count(),
    }

    status = request.GET.get('status', '').strip()
    qs = pre_status_qs
    if status == 'published':
        qs = qs.filter(is_published=True)
    elif status == 'draft':
        qs = qs.filter(is_published=False)

    qs = qs.annotate(month_rank=MONTH_RANK).order_by(
        '-school_year', 'month_rank', 'date_start', 'order', 'pk')

    paginator = Paginator(qs, OLYMPIADS_PER_PAGE)
    page = paginator.get_page(request.GET.get('page'))
    for olympiad in page.object_list:
        olympiad.site_url = _site_url(olympiad) if olympiad.is_published else ''

    qs_dict = request.GET.copy()
    qs_dict.pop('page', None)

    return render_backoffice(
        request,
        'backoffice/content/olympiads/list.html',
        active='olympiads',
        page_title='Олимпиады',
        context={
            'page': page,
            'paginator': paginator,
            'all_regions': Region.objects.filter(is_active=True) if request.user.is_superuser else None,
            'filters': {'status': status, 'region': region_slug, 'q': q, 'participates': participates},
            'status_chips': make_published_chips(request, counts=status_counts, active=status),
            'base_qs': qs_dict.urlencode(),
        },
    )


@require_POST
@backoffice_required
def content_olympiads_create(request):
    """Пустой черновик текущего месяца и учебного года → сразу edit (lazy-draft)."""
    if request.user.is_superuser:
        region = Region.objects.filter(is_active=True).order_by('-is_default', 'pk').first()
    else:
        region_id = getattr(request.user, 'manager_region_id', None)
        region = Region.objects.filter(pk=region_id).first() if region_id else None

    if region is None:
        messages.error(request, 'Не удалось определить регион. Создай регион или назначь его менеджеру.')
        return redirect('backoffice:content_olympiads_list')

    today = timezone.localdate()
    olympiad = Olympiad.objects.create(
        region=region,
        title='',
        level=Olympiad.Level.CITY,
        school_year=current_school_year(today),
        month=today.month,
        is_published=False,
    )
    return redirect('backoffice:content_olympiads_edit', pk=olympiad.pk)


@never_cache
@backoffice_required
def content_olympiads_edit(request, pk):
    olympiad = _get_olympiad_for_user(request, pk)
    # ModelForm мутирует instance — регион фиксируем ДО init формы
    # ([[feedback_modelform_mutates_instance]]); в форме региона нет, это страховка.
    original_region_id = olympiad.region_id

    if request.method == 'POST':
        form = OlympiadEditForm(request.POST, instance=olympiad)
        result_fs = OlympiadResultFormSet(request.POST, instance=olympiad, prefix='results')
        # Список, не генератор: валидируем всё сразу, чтобы показать все ошибки.
        if all([form.is_valid(), result_fs.is_valid()]):
            with transaction.atomic():
                saved = form.save(commit=False)
                saved.region_id = original_region_id
                saved.save()
                result_fs.save()
            messages.success(request, 'Олимпиада сохранена.')
            return redirect('backoffice:content_olympiads_edit', pk=saved.pk)
    else:
        form = OlympiadEditForm(instance=olympiad)
        result_fs = OlympiadResultFormSet(instance=olympiad, prefix='results')

    return render_backoffice(
        request,
        'backoffice/content/olympiads/edit.html',
        active='olympiads',
        page_title=f'Олимпиады · {Truncator(olympiad.title).chars(60) or "Новая олимпиада"}',
        context={
            'olympiad': olympiad,
            'form': form,
            'form_id': OLYMPIAD_FORM_ID,
            'result_fs': result_fs,
            'formset_errors': _formset_errors([('Итоги', result_fs)]),
            'translation_langs': TRANSLATION_LANGS,
            'site_url': _site_url(olympiad) if olympiad.is_published else '',
        },
    )


@require_POST
@backoffice_required
def content_olympiads_delete(request, pk):
    olympiad = _get_olympiad_for_user(request, pk)
    title = olympiad.title or f'Олимпиада #{olympiad.pk}'
    olympiad.delete()  # итоги — каскадом
    messages.success(request, f'Олимпиада «{title}» удалена.')
    return redirect('backoffice:content_olympiads_list')
