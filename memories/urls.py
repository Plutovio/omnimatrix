from django.urls import path
from . import views

app_name = 'memories'

urlpatterns = [
    path('', views.archive, name='archive'),
    path('<slug:slug>/', views.album_detail, name='album_detail'),
]
