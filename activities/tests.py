from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts.models import User
from regions.models import Region

from .models import Activity, ActivityGroup


class PricePeriodTests(TestCase):
    """Цена за месяц / за курс: подпись, публичная страница, бэкофис."""

    def setUp(self):
        self.astana = Region.objects.get(slug='astana')
        self.vibe = Activity.objects.get(region=self.astana, name_ru='Вайбкодинг')

    def test_suffix(self):
        group = ActivityGroup(price=40000)
        with translation.override('ru'):
            self.assertEqual(group.price_display + group.price_suffix, '40 000 ₸/мес')
            group.price_period = 'course'
            self.assertEqual(group.price_display + group.price_suffix, '40 000 ₸\xa0за курс')

    def test_public_page(self):
        html = self.client.get('/ru/astana/activities/').content.decode()
        self.assertEqual(html.count('40 000 ₸\xa0за курс'), 1)
        self.assertIn('30 000 ₸/мес', html)

    def test_backoffice_form_saves_period(self):
        self.client.force_login(User.objects.create_superuser(username='su', email='su@example.com', password='x'))
        group = self.vibe.groups.get()
        url = reverse('backoffice:content_activities_group_edit', kwargs={'gpk': group.pk})
        page = self.client.get(url)
        self.assertContains(page, 'name="price_period"')
        form = page.context['form']
        data = {form[n].html_name: form[n].value() for n in form.fields if form[n].value() is not None}
        management = page.context['slot_fs'].management_form
        data.update({management[n].html_name: management[n].value() for n in management.fields})
        self.assertEqual(data['price_period'], 'course')
        resp = self.client.post(url, {**data, 'price_period': 'month'})
        self.assertEqual(resp.status_code, 302)
        group.refresh_from_db()
        self.assertEqual((group.price, group.price_period), (40000, 'month'))


class SchoolAnswersSeedTests(TestCase):
    """Миграция 0017 на свежей БД: ответы школы от 2026-12-19."""

    def setUp(self):
        self.astana = Activity.objects.filter(region__slug='astana', is_published=True)

    def test_astana(self):
        translation.activate('ru')
        self.assertEqual(self.astana.count(), 33)
        robotics = self.astana.get(name_ru='Space robotics')
        self.assertEqual(
            [g.schedule_display for g in robotics.groups.all()],
            ['Пн, Ср · 16:00–17:00', 'Вт, Чт · 16:00–17:00'],
        )
        self.assertEqual(self.astana.get(name_ru='Таеквондо').location_ru, 'рядом с кабинетом S314')
        for name in ('Вайбкодинг', 'Математический кружок «Пятёрочка»'):
            activity = self.astana.get(name_ru=name)
            self.assertTrue(activity.description_ru and activity.description_kk and activity.description_en)
        self.assertEqual(
            list(ActivityGroup.objects.filter(price_period='course').values_list('activity__name_ru', flat=True)),
            ['Вайбкодинг'],
        )

    def test_kazakh_6_follows_kazakh_2_3(self):
        translation.activate('ru')
        names = list(self.astana.filter(section__slug='academic').order_by('order', 'pk').values_list('name_ru', flat=True))
        position = names.index('Казахский язык 6 класс')
        self.assertEqual(names[position - 1], 'Казахский язык 2–3 классы')
        group = self.astana.get(name_ru='Казахский язык 6 класс').groups.get()
        self.assertEqual(group.schedule_display, 'Пн, Ср · 16:00–16:50')
        self.assertEqual((group.classes, group.price, group.teacher_name), ([6], 30000, 'Айтбике'))

    def test_aktau_untouched(self):
        self.assertFalse(Activity.objects.filter(region__slug='aktau', name_ru='Казахский язык 6 класс').exists())
