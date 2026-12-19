from django.urls import path
from . import views

app_name = 'queries'

urlpatterns = [
    path('', views.queries_page, name='index'),
    path('success/', views.query_success, name='success'),
]
