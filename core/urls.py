from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    path('', views.home, name='home'),
    path('search/', views.site_search, name='search'),
    path('api/search-suggestions/', views.search_suggestions, name='search_suggestions'),
]

