from modeltranslation.translator import TranslationOptions, register

from .models import Olympiad


@register(Olympiad)
class OlympiadTranslationOptions(TranslationOptions):
    # Названия из реестра школы есть только по-русски: kk/en → fallback на ru (Р-8).
    fields = ('title',)
