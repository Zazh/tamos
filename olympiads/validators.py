import re

from django.core.exceptions import ValidationError

# Одно слово из букв (допустим дефис: «Анна-Мария»), пробел, одна заглавная буква, точка.
_STUDENT_RE = re.compile(r'^[^\W\d_]+(?:-[^\W\d_]+)* ([^\W\d_])\.$')

# Текст видят только admin и бэкофис (интерфейс на русском) — в .po не выносим.
STUDENT_FORMAT_MESSAGE = (
    'Формат: Имя Ф. — имя и первая буква фамилии с точкой. '
    'Полные фамилии учеников на сайте не публикуем.'
)


def validate_student_name(value: str) -> None:
    """Р-5: ученик в итогах — только «Имя Ф.», без фамилии целиком и отчества."""
    match = _STUDENT_RE.match(value or '')
    if not match or not match.group(1).isupper():
        raise ValidationError(STUDENT_FORMAT_MESSAGE, code='student_format')
