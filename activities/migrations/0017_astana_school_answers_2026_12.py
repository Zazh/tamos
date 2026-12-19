"""Ответы школы по кружкам Астаны от 2026-12-19 + новая секция казахского языка.

Дельта к 0015 (вопросы к ЦДО — `memory/journal/2026-11.md`, запись 25.11).
Только регион `astana`, данные inline:
- Space robotics: Пн/Ср 16:00–17:00 — «до 18:00» в PDF было опечаткой;
- Таеквондо: занятия рядом с кабинетом S314 (в самом зале — Студия танца);
- Вайбкодинг: текст школы (5 встреч в школе, 1 онлайн, остальное — практика),
  40 000 ₸ — цена всего курса, график согласуется с родителями;
- «Пятёрочка»: текст школы;
- новый кружок «Казахский язык 6 класс».

ru/kk — тексты школы, en — наш перевод. Описания для казахского 6 класса школа
не дала — поле пустое; телефон Айтбике — из снятого «Кружка казахского языка
и литературы» (владелец, 2026-12-19: преподаватель тот же).

Точечно: группы действующих кружков не пересоздаются. Идемпотентно: кружок
ищется в регионе по `name_ru`. Откат = бэкап БД.
"""
from datetime import time

from django.db import migrations


REGION_SLUG = 'astana'
LANGS = ('ru', 'kk', 'en')

TAEKWONDO_LOCATION = {
    'ru': 'рядом с кабинетом S314',
    'kk': 'S314 кабинетінің жанында',
    'en': 'next to room S314',
}

VIBE_CODING_DESCRIPTION = {
    'ru': (
        'Курс «Вайбкодинг» — это 12 практических занятий, где вы научитесь создавать '
        'проекты и приложения с помощью нейросетей в комфортном и творческом темпе. '
        'Формат сочетает 5 живых встреч в школе, 1 онлайн-занятие и остальные модули для '
        'закрепления навыков на реальных задачах. Отлично подойдёт тем, кто хочет быстро '
        'превращать идеи в работающий продукт без скучной зубрёжки теории.\n'
        'График занятий согласовывается с родителями.'
    ),
    'kk': (
        '«Вайбкодинг» курсы — бұл 12 практикалық сабақтан тұратын бағдарлама, онда сіз '
        'нейрожелілердің көмегімен жобалар мен қосымшалар жасауды еркін әрі шығармашылық '
        'форматта меңгересіз. Оқу барысында мектепте 5 офлайн сабақ, 1 онлайн сабақ және '
        'дағдыларды нақты тапсырмалар арқылы бекітуге арналған қалған сабақтар өтеді. '
        'Құрғақ теориясыз идеяны тез әрі нақты нәтижеге айналдырғысы келетіндерге '
        'таптырмас мүмкіндік.\n'
        'Сабақ кестесі ата-аналармен келісіледі.'
    ),
    'en': (
        'Vibe Coding is a course of 12 hands-on lessons where you learn to build projects '
        'and apps with the help of neural networks at a comfortable, creative pace. The '
        'format combines 5 in-person sessions at school, 1 online lesson and further '
        'modules for practising your skills on real tasks. A great fit for anyone who '
        'wants to turn ideas into a working product quickly, without tedious theory.\n'
        'The schedule is agreed with parents.'
    ),
}

PYATEROCHKA_DESCRIPTION = {
    'ru': (
        'Дополнительные занятия секции «Пятёрочка» помогают пятиклассникам уверенно '
        'разобраться в школьной математике, закрыть пробелы и прокачать логику без '
        'лишнего стресса. Занятия проходят в понятном и поддерживающем формате с разбором '
        'типовых задач и контрольных работ. Отличная опора, чтобы чувствовать себя '
        'спокойнее на уроках и получать крепкие пятёрки.'
    ),
    'kk': (
        '«Пятёрочка» секциясының қосымша сабақтары 5-сынып оқушыларына мектеп '
        'математикасын еркін меңгеріп, олқылықтарды толтыруға және логикасын дамытуға '
        'артық қысымсыз көмектеседі. Сабақтар түсінікті әрі қолдаушы форматта өтіп, '
        'негізгі есептер мен бақылау жұмыстары талданады. Сабақта сенімді болуға және '
        'берік «бестік» бағаларға қол жеткізуге жақсы тірек.'
    ),
    'en': (
        'Pyaterochka extra classes help fifth-graders get to grips with school maths, '
        'close gaps and strengthen their logic without unnecessary stress. Lessons are '
        'clear and supportive, working through typical problems and tests. A solid '
        'support for feeling calmer in class and earning top marks.'
    ),
}

KAZAKH_6 = {
    'name': {
        'ru': 'Казахский язык 6 класс',
        'kk': 'Қазақ тілі 6 сынып',
        'en': 'Kazakh Language, Grade 6',
    },
    'location': '205',
    'teacher_name': 'Айтбике',
    'teacher_phone': '+77085852027',
    'classes': [6],
    'price': 30000,
    'days': ('mon', 'wed'),
    'start': time(16, 0),
    'end': time(16, 50),
    # Сразу после «Казахский язык 2–3 классы» (порядок в каталоге — шаг 10).
    'after': 'Казахский язык 2–3 классы',
}


def _set_i18n(obj, base, values):
    """values: dict ru/kk/en или строка (одно значение на все языки)."""
    if isinstance(values, str):
        values = {lang: values for lang in LANGS}
    setattr(obj, base, values['ru'])
    for lang in LANGS:
        setattr(obj, f'{base}_{lang}', values[lang])


def apply_answers(apps, schema_editor):
    Region = apps.get_model('regions', 'Region')
    Section = apps.get_model('activities', 'ActivitySection')
    Activity = apps.get_model('activities', 'Activity')
    Group = apps.get_model('activities', 'ActivityGroup')
    Slot = apps.get_model('activities', 'ScheduleSlot')

    region = Region.objects.filter(slug=REGION_SLUG).first()
    if region is None:
        return
    in_region = Activity.objects.filter(region=region)

    def published(name):
        activity = in_region.filter(name_ru=name, is_published=True).order_by('order', 'pk').first()
        if activity is None:
            # Кружок переименовали или сняли в бэкофисе — не угадываем.
            print(f'\n  activities.0017: кружок «{name}» не найден в Астане — пропущен')
        return activity

    if robotics := published('Space robotics'):
        Slot.objects.filter(
            group__activity=robotics,
            day__in=('mon', 'wed'),
            start_time=time(16, 0),
            end_time=time(18, 0),
        ).update(end_time=time(17, 0))

    if taekwondo := published('Таеквондо'):
        _set_i18n(taekwondo, 'location', TAEKWONDO_LOCATION)
        taekwondo.save()

    if vibe := published('Вайбкодинг'):
        _set_i18n(vibe, 'description', VIBE_CODING_DESCRIPTION)
        vibe.save()
        vibe.groups.update(price=40000, price_period='course')

    if pyaterochka := published('Математический кружок «Пятёрочка»'):
        _set_i18n(pyaterochka, 'description', PYATEROCHKA_DESCRIPTION)
        pyaterochka.save()

    club = KAZAKH_6
    if in_region.filter(name_ru=club['name']['ru']).exists():
        return
    neighbour = published(club['after'])
    section = neighbour.section if neighbour else Section.objects.get(slug='academic')
    kazakh = Activity(region=region, section=section, is_published=True)
    kazakh.order = neighbour.order + 5 if neighbour else 1000
    _set_i18n(kazakh, 'name', club['name'])
    _set_i18n(kazakh, 'location', club['location'])
    _set_i18n(kazakh, 'description', '')
    kazakh.save()
    group = Group(activity=kazakh, order=10, classes=club['classes'], price=club['price'])
    _set_i18n(group, 'label', '')
    _set_i18n(group, 'teacher_name', club['teacher_name'])
    group.teacher_phone = club['teacher_phone']
    _set_i18n(group, 'teacher_bio', '')
    group.save()
    for position, day in enumerate(club['days'], start=1):
        Slot.objects.create(
            group=group, day=day, start_time=club['start'], end_time=club['end'], order=position * 10,
        )


def noop(apps, schema_editor):
    """Откат = восстановление из бэкапа БД; обратной трансформации нет."""


class Migration(migrations.Migration):
    dependencies = [
        ('activities', '0016_activitygroup_price_period'),
        ('regions', '0005_seed_inactive_cities'),
    ]
    operations = [
        migrations.RunPython(apply_answers, noop),
    ]
