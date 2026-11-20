from django.urls import path, reverse_lazy
from django.contrib.auth import views as auth_views
from . import views
from . import admin_portal

app_name = 'accounts'

urlpatterns = [
    path('login/', views.login_view, name='login'),
    path('otp-verify/', views.otp_verify_view, name='otp_verify'),
    path('otp-setup/', views.otp_setup_view, name='otp_setup'),
    path('webhooks/brevo/', views.brevo_webhook, name='brevo_webhook'),
    path('email/unsubscribe/<str:token>/', views.unsubscribe_view, name='unsubscribe'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('admin-portal/', admin_portal.portal_view, name='admin_portal'),
    path('admin-portal/health/', admin_portal.health_check_view, name='admin_portal_health'),
    path('portal/', views.portal_redirect, name='portal'),
    path('change-password/', views.change_password, name='change_password'),
    path('password-reset/', auth_views.PasswordResetView.as_view(
        template_name='accounts/password_reset.html',
        email_template_name='accounts/password_reset_email.html',
        success_url=reverse_lazy('accounts:password_reset_done'),
    ), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='accounts/password_reset_done.html',
    ), name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='accounts/password_reset_confirm.html',
        success_url=reverse_lazy('accounts:password_reset_complete'),
    ), name='password_reset_confirm'),
    path('password-reset-complete/', auth_views.PasswordResetCompleteView.as_view(
        template_name='accounts/password_reset_complete.html',
    ), name='password_reset_complete'),
    path('profile/edit/', views.profile, name='profile_edit'),
    path('profile/', views.profile_redirect, name='profile'),
]
