from django.urls import path

from .views import OlympiadListView

app_name = 'olympiads'

urlpatterns = [
    path('olympiads/', OlympiadListView.as_view(), name='list'),
]
