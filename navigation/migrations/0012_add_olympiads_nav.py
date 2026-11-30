"""Добавляет NavItem «Олимпиады и конкурсы» первым пунктом секции «Жизнь школы» (Р-1).

`order` считается на момент наката, а не константой: на проде порядок пунктов мог быть
изменён superuser'ом в бэкофисе «Сайт → Меню». Пункт встаёт строго раньше минимального
`order` остальных опубликованных пунктов секции; если минимум 0 — остальные сдвигаются на 1.
"""
from django.db import migrations
from django.db.models import F, Min

ITEM = {
    'section_slug': 'school-life',
    'slug': 'olympiads',
    'url_name': 'olympiads:list',
    'label_ru': 'Олимпиады и конкурсы',
    # «байқау» — термин казахских страниц календаря «Астана дарыны» (и утверждённого макета).
    'label_kk': 'Олимпиадалар мен байқаулар',
    'label_en': 'Olympiads & Competitions',
}


def add_item(apps, schema_editor):
    NavSection = apps.get_model('navigation', 'NavSection')
    NavItem = apps.get_model('navigation', 'NavItem')
    section = NavSection.objects.filter(slug=ITEM['section_slug']).first()
    if section is None:
        return
    others = NavItem.objects.filter(section=section).exclude(slug=ITEM['slug'])
    first = others.filter(is_published=True).aggregate(m=Min('order'))['m']
    if first is None:
        order = 10
    elif first > 0:
        order = first - 1
    else:
        others.update(order=F('order') + 1)
        order = 0
    NavItem.objects.update_or_create(
        slug=ITEM['slug'],
        defaults={
            'section': section,
            'label': ITEM['label_ru'],
            'label_ru': ITEM['label_ru'],
            'label_kk': ITEM['label_kk'],
            'label_en': ITEM['label_en'],
            'url_name': ITEM['url_name'],
            'is_top_nav': False,
            'order': order,
            'is_published': True,
        },
    )


def remove_item(apps, schema_editor):
    NavItem = apps.get_model('navigation', 'NavItem')
    NavItem.objects.filter(slug=ITEM['slug']).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('navigation', '0011_add_team_nav'),
        ('olympiads', '0001_initial'),
    ]
    operations = [
        migrations.RunPython(add_item, remove_item),
    ]
