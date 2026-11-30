"""Olympiad edit-форма (раздел «Лента → Олимпиады») + inline-formset итогов.

Создание — lazy-draft во view, поэтому форма только для правки: региона в ней нет
(не подменяется из POST). Месяц и учебный год при заданной `date_start` модель
пересчитывает сама (`Olympiad.save`); проверки дат и региона новости — в
`Olympiad.clean()`, их ModelForm вызывает в `_post_clean`. Перевод названий — руками
(Р-8: авто-перевод не закладываем), SEO нет (у олимпиады нет своей страницы).
"""

from django import forms
from django.forms import inlineformset_factory
from django.utils import timezone

from events.models import Event
from olympiads.models import MONTH_CHOICES, Olympiad, OlympiadResult, current_school_year

from .._common import _apply_backoffice_widget_classes, _localized, apply_out_of_form_attrs


OLYMPIAD_FORM_ID = 'olympiad-edit-form'


class NewsChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        # published_at хранится в UTC: дату подписи — по Алматы, как на сайте.
        return f'{timezone.localtime(obj.published_at):%d.%m.%Y} · {obj.title}'


class OlympiadEditForm(forms.ModelForm):
    school_year = forms.TypedChoiceField(label='Учебный год', coerce=int)
    news = NewsChoiceField(
        queryset=Event.objects.none(),
        required=False,
        empty_label='— без новости —',
        label='Новость',
    )

    class Meta:
        model = Olympiad
        fields = (
            'level', 'school_year', 'month', 'date_start', 'date_end',
            'participates', 'news', 'is_published',
        ) + _localized('title')
        widgets = {
            # `type=date` ждёт ISO-значение независимо от локали.
            'date_start': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'date_end': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'participates': forms.CheckboxInput(),
            'is_published': forms.CheckboxInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        instance = self.instance
        _apply_backoffice_widget_classes(self)

        self.fields['month'].choices = [('', 'В течение года')] + MONTH_CHOICES
        current = current_school_year()
        years = sorted({current - 1, current, current + 1, instance.school_year})
        self.fields['school_year'].choices = [(y, f'{y}–{y + 1}') for y in years]

        # Только новости региона олимпиады: pk чужого региона из POST — ошибка формы.
        self.fields['news'].queryset = (
            Event.objects.filter(region_id=instance.region_id).order_by('-published_at', '-pk')
        )
        for name in ('level', 'school_year', 'month', 'news'):
            self.fields[name].widget.attrs['class'] = 'bo-select'

        apply_out_of_form_attrs(self, OLYMPIAD_FORM_ID, bases=(), file_fields=('is_published',))

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('is_published') and not (cleaned.get('title_ru') or '').strip():
            raise forms.ValidationError(
                'Чтобы опубликовать олимпиаду, заполните название на русском.'
            )
        return cleaned


class OlympiadResultForm(forms.ModelForm):
    class Meta:
        model = OlympiadResult
        fields = ('student', 'grade', 'subject', 'award', 'mentor')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_backoffice_widget_classes(self)
        self.fields['student'].widget.attrs['placeholder'] = 'Имя Ф.'
        self.fields['subject'].widget.attrs['placeholder'] = 'Предмет'
        self.fields['mentor'].widget.attrs['placeholder'] = 'Наставник'
        self.fields['grade'].choices = [('', 'Класс')] + [(n, f'{n} кл.') for n in range(1, 12)]
        self.fields['award'].choices = [('', 'Награда')] + list(OlympiadResult.Award.choices)
        for name in ('grade', 'award'):
            self.fields[name].widget.attrs['class'] = 'bo-select'


OlympiadResultFormSet = inlineformset_factory(
    parent_model=Olympiad,
    model=OlympiadResult,
    form=OlympiadResultForm,
    extra=0,
    can_delete=True,
)
