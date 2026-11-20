from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import User
from .models import MemberProfile, LoginAttempt, ActivityLog, EmailLog, EmailOutbox, EmailSuppression
from django.utils import timezone


class MemberProfileInline(admin.StackedInline):
    model = MemberProfile
    can_delete = False
    extra = 1
    fields = ['role', 'division', 'team_member', 'photo', 'bio', 'linkedin_url', 'github_url', 'must_change_password', 'is_active']


class CustomUserAdmin(UserAdmin):
    inlines = [MemberProfileInline]
    list_display = ['username', 'email', 'first_name', 'last_name', 'is_active', 'is_staff', 'date_joined']
    list_filter = ['is_active', 'is_staff', 'groups']


admin.site.unregister(User)
admin.site.register(User, CustomUserAdmin)


@admin.register(MemberProfile)
class MemberProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'role', 'division', 'must_change_password', 'is_active']
    list_editable = ['role', 'is_active']
    list_filter = ['role', 'division', 'is_active']
    search_fields = ['user__username', 'user__email']


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'action', 'model_name', 'object_repr', 'timestamp']
    list_filter = ['action', 'model_name']
    search_fields = ['user__username', 'object_repr']
    readonly_fields = ['user', 'action', 'model_name', 'object_id', 'object_repr', 'timestamp', 'details']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(LoginAttempt)
class LoginAttemptAdmin(admin.ModelAdmin):
    list_display = ['username', 'ip_address', 'timestamp', 'success']
    list_filter = ['success']
    readonly_fields = ['username', 'ip_address', 'timestamp', 'success']


@admin.register(EmailOutbox)
class EmailOutboxAdmin(admin.ModelAdmin):
    list_display = ['recipient', 'email_type', 'subject', 'status', 'attempts', 'max_attempts', 'send_after', 'created_at']
    list_filter = ['status', 'email_type']
    search_fields = ['recipient', 'subject', 'dedup_key']
    readonly_fields = ['created_at', 'sent_at']
    actions = ['retry_selected_emails', 'cancel_selected_emails']

    @admin.action(description="Retry selected outbox emails (reset to pending)")
    def retry_selected_emails(self, request, queryset):
        count = queryset.filter(status__in=['failed', 'cancelled']).update(
            status='pending',
            send_after=timezone.now(),
            last_error=''
        )
        self.message_user(request, f"{count} email(s) marked pending for retry.")

    @admin.action(description="Cancel selected pending outbox emails")
    def cancel_selected_emails(self, request, queryset):
        count = queryset.filter(status='pending').update(
            status='cancelled',
            last_error='Cancelled by administrator in Django admin'
        )
        self.message_user(request, f"{count} email(s) cancelled.")


@admin.register(EmailSuppression)
class EmailSuppressionAdmin(admin.ModelAdmin):
    list_display = ['email', 'reason', 'created_at']
    list_filter = ['reason']
    search_fields = ['email']


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = ['recipient', 'email_type', 'subject', 'status', 'created_at']
    list_filter = ['status', 'email_type']
    search_fields = ['recipient', 'subject', 'dedup_key']
    readonly_fields = ['recipient', 'subject', 'email_type', 'dedup_key', 'status', 'error_message', 'created_at']
    actions = ['retry_failed_emails']

    def has_add_permission(self, request):
        return False

    @admin.action(description="Retry sending failed emails")
    def retry_failed_emails(self, request, queryset):
        failed_logs = queryset.filter(status='failed')
        retried = 0
        for log in failed_logs:
            if log.application:
                from applications.emails import send_application_status_email
                res = send_application_status_email(log.application, send_email=True)
                if res == 'sent':
                    log.status = 'sent'
                    log.save()
                    retried += 1
            else:
                from django.core.mail import send_mail
                from django.conf import settings
                try:
                    send_mail(
                        log.subject,
                        "Retried notification message.",
                        getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@omnimatrix.club'),
                        [log.recipient],
                        fail_silently=False
                    )
                    log.status = 'sent'
                    log.save()
                    retried += 1
                except Exception as e:
                    log.error_message = str(e)
                    log.save()
        self.message_user(request, f"Processed {failed_logs.count()} failed email(s). Succeeded: {retried}.")


