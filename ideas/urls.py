from django.urls import path
from . import views

app_name = 'ideas'

urlpatterns = [
    path('', views.idea_list, name='list'),
    path('submit/', views.submit_idea, name='submit'),
    path('submit/success/', views.submission_success, name='submission_success'),
    path('manage/', views.manage_submissions, name='manage_submissions'),
    path('<slug:slug>/', views.idea_detail, name='detail'),
]

