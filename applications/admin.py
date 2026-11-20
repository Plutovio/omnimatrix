from django.contrib import admin
from import_export.admin import ExportActionModelAdmin
from import_export import resources
from .models import Application, InterviewSlot
from .emails import send_application_status_email, send_interview_invite, send_interview_cancellation


class ApplicationResource(resources.ModelResource):
    class Meta:
        model = Application
        fields = ('id', 'name', 'email', 'year', 'branch', 'branch_other', 'why_join',
                  'skills', 'submitted_at', 'status', 'assigned_division', 'notes')


class InterviewSlotInline(admin.TabularInline):
    model = InterviewSlot
    extra = 0
    fields = ['start_time', 'end_time', 'location_or_link', 'reviewer', 'is_booked']


@admin.register(Application)
class ApplicationAdmin(ExportActionModelAdmin):
    resource_class = ApplicationResource
    list_display = ['name', 'email', 'year', 'branch', 'status', 'assigned_division', 'submitted_at']
    list_editable = ['status']
    list_filter = ['status', 'year', 'branch', 'assigned_division']
    search_fields = ['name', 'email', 'why_join', 'skills']
    ordering = ['-submitted_at']
    readonly_fields = ['name', 'email', 'year', 'branch', 'branch_other', 'why_join',
                       'skills', 'skills_other', 'skill_levels', 'submitted_at', 'website']
    inlines = [InterviewSlotInline]
    actions = ['accept_selected', 'reject_selected', 'resend_interview_links']
    fieldsets = [
        ('Applicant', {'fields': ['name', 'email', 'year', 'branch', 'branch_other', 'submitted_at']}),
        ('Application', {'fields': ['why_join', 'skills', 'skills_other', 'skill_levels']}),
        ('Review & Assignment', {'fields': ['status', 'assigned_division', 'notes']}),
        ('Spam Check', {'classes': ['collapse'], 'fields': ['website']}),
    ]

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        old_status = None
        if change and obj.pk:
            old_status = Application.objects.get(pk=obj.pk).status
        super().save_model(request, obj, form, change)

        # Trigger status change email
        if old_status and old_status != obj.status:
            result = send_application_status_email(obj, old_status=old_status)
            if result == 'skipped_no_email':
                self.message_user(
                    request,
                    f"Warning: Application for {obj.name} updated to {obj.get_status_display()}, but no email is on file.",
                    level='warning'
                )
            elif result == 'sent':
                self.message_user(
                    request,
                    f"Status for {obj.name} updated to {obj.get_status_display()} and email sent to {obj.email}."
                )

    @admin.action(description="Accept selected applications (send welcome email)")
    def accept_selected(self, request, queryset):
        sent, skipped = 0, 0
        for app in queryset:
            old_status = app.status
            app.status = 'accepted'
            app.save()
            res = send_application_status_email(app, old_status=old_status)
            if res == 'sent':
                sent += 1
            elif res == 'skipped_no_email':
                skipped += 1
        self.message_user(request, f"Accepted {queryset.count()} application(s). Emails sent: {sent}, Skipped (no email): {skipped}.")

    @admin.action(description="Reject selected applications (send update email)")
    def reject_selected(self, request, queryset):
        sent, skipped = 0, 0
        for app in queryset:
            old_status = app.status
            app.status = 'rejected'
            app.save()
            res = send_application_status_email(app, old_status=old_status)
            if res == 'sent':
                sent += 1
            elif res == 'skipped_no_email':
                skipped += 1
        self.message_user(request, f"Rejected {queryset.count()} application(s). Emails sent: {sent}, Skipped (no email): {skipped}.")

    @admin.action(description="Resend interview booking link to shortlisted candidates")
    def resend_interview_links(self, request, queryset):
        shortlisted = queryset.filter(status='shortlisted')
        sent = 0
        for app in shortlisted:
            if send_interview_invite(app, resend=True) == 'sent':
                sent += 1
        self.message_user(request, f"Resent interview link to {sent} shortlisted candidate(s).")


@admin.register(InterviewSlot)
class InterviewSlotAdmin(admin.ModelAdmin):
    list_display = ['start_time', 'end_time', 'location_or_link', 'reviewer', 'is_booked', 'application']
    list_filter = ['is_booked', 'reviewer']
    search_fields = ['location_or_link', 'application__name', 'application__email']

    def delete_model(self, request, obj):
        if obj.is_booked and obj.application:
            send_interview_cancellation(obj.application, obj, cancelled_by='staff')
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for slot in queryset:
            if slot.is_booked and slot.application:
                send_interview_cancellation(slot.application, slot, cancelled_by='staff')
        super().delete_queryset(request, queryset)
