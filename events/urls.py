from django.urls import path
from . import views

app_name = 'events'

urlpatterns = [
    path('', views.event_list, name='list'),
    path('competitions/<slug:slug>/', views.competition_detail, name='competition_detail'),
    path('<slug:slug>/', views.event_detail, name='detail'),
    path('<slug:slug>/registration-success/', views.registration_success, name='registration_success'),
]

