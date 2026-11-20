from django.urls import path
from . import views

app_name = 'community'

urlpatterns = [
    path('', views.community, name='community'),
    path('skills/', views.skill_tracks, name='skills'),
    path('updates/<slug:slug>/', views.update_detail, name='update_detail'),
]

