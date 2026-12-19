from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),
    path('search/', views.site_search, name='search'),
    path('api/search-suggestions/', views.search_suggestions, name='search_suggestions'),
    path('privacy/', views.privacy_policy, name='privacy'),
    path('terms/', views.terms_of_use, name='terms'),
    path('robots.txt', views.robots_txt, name='robots_txt'),
    path('health/', views.health_check, name='health_check'),
]

