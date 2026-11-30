from django.contrib import admin
from modeltranslation.admin import TabbedTranslationAdmin

from events.models import Event
from regions.admin import RegionScopedAdminMixin

from .models import Olympiad, OlympiadResult


class OlympiadResultInline(admin.TabularInline):
    model = OlympiadResult
    extra = 0
    fields = ('student', 'grade', 'subject', 'award', 'mentor', 'order')


@admin.register(Olympiad)
class OlympiadAdmin(RegionScopedAdminMixin, TabbedTranslationAdmin):
    list_display = ('title', 'when', 'level', 'participates', 'is_published')
    list_filter = ('region', 'level', 'participates', 'school_year')
    list_select_related = ('region',)
    search_fields = ('title',)
    readonly_fields = ('created_at', 'updated_at')
    inlines = [OlympiadResultInline]
    fieldsets = (
        ('Основное', {
            'fields': ('region', 'is_published', 'title', 'level', 'participates', 'news'),
        }),
        ('Когда', {
            'fields': ('school_year', 'month', ('date_start', 'date_end'), 'order'),
        }),
        ('Служебное', {
            'fields': (('created_at', 'updated_at'),),
        }),
    )

    @admin.display(description='Месяц / дата', ordering='date_start')
    def when(self, obj):
        return obj.date_display or obj.get_month_display() or 'в течение года'

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Менеджеру — только новости своего региона; чужой регион у superuser ловит clean().
        if (
            db_field.name == 'news'
            and not request.user.is_superuser
            and request.user.manager_region_id
        ):
            kwargs['queryset'] = Event.objects.filter(region_id=request.user.manager_region_id)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
