from django.urls import path
from . import views

app_name = 'applications'

urlpatterns = [
    path('', views.apply, name='apply'),
    path('success/', views.success, name='success'),
    path('verify-email/<str:token>/', views.verify_email, name='verify_email'),
    path('interview/book/<str:token>/', views.book_interview, name='book_interview'),
    path('interview/download-ics/<str:token>/', views.download_ics, name='download_ics'),
    path('interview/ics/<str:token>/', views.download_ics, name='download_ics_alias'),
    path('email-preview/', views.email_template_preview, name='email_preview'),
]

