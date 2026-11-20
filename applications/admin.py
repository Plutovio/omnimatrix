from django.contrib import admin
from import_export.admin import ExportActionModelAdmin
from import_export import resources
from .models import Application, InterviewSlot, ApplicationStatusChange, InterviewFeedback, InterviewTimeRequest
from .services import change_status
from .emails import send_interview_invite, send_interview_cancellation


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
    list_display = ['name', 'email', 'year', 'branch', 'status', 'decision_state', 'assigned_division', 'submitted_at']
    list_filter = ['status', 'decision_state', 'year', 'branch', 'assigned_division']
    search_fields = ['name', 'email', 'why_join', 'skills']
    ordering = ['-submitted_at']
    readonly_fields = ['submitted_at', 'status_changed_at', 'website']
    inlines = [InterviewSlotInline]
    actions = ['accept_selected', 'waitlist_selected', 'reject_selected', 'shortlist_selected', 'resend_interview_links']
    fieldsets = [
        ('Applicant', {'fields': ['name', 'email', 'year', 'branch', 'branch_other', 'submitted_at', 'email_verified', 'email_status']}),
        ('Application', {'fields': ['why_join', 'skills', 'skills_other', 'skill_levels']}),
        ('Review & Assignment', {'fields': ['status', 'decision_state', 'status_before_hold', 'assigned_division', 'feedback_message', 'notes']}),
        ('Privacy', {'classes': ['collapse'], 'fields': ['consent_at', 'anonymized_at', 'website']}),
    ]

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        if change and obj.pk:
            old_status = Application.objects.get(pk=obj.pk).status
            if old_status != obj.status:
                target_status = obj.status
                # Revert to old status before letting change_status do the official transition
                obj.status = old_status
                super().save_model(request, obj, form, change)
                res = change_status(
                    application=obj,
                    new_status=target_status,
                    user=request.user,
                    source='admin',
                    send_email=True,
                    feedback_message=obj.feedback_message,
                )
                if res['held']:
                    self.message_user(request, f"Status for {obj.name} set to {target_status} (Held - pending core team release).", level='info')
                elif res['email_result'] == 'skipped_no_email':
                    self.message_user(request, f"Warning: Application for {obj.name} updated to {obj.get_status_display()}, but no email is on file.", level='warning')
                else:
                    self.message_user(request, f"Status for {obj.name} updated to {obj.get_status_display()} (email: {res['email_result']}).")
                return

        super().save_model(request, obj, form, change)

    @admin.action(description="Accept selected applications")
    def accept_selected(self, request, queryset):
        queued, held, skipped = 0, 0, 0
        for app in queryset:
            res = change_status(app, 'accepted', user=request.user, source='admin')
            if res['held']:
                held += 1
            elif res['email_result'] in ('queued', 'sent'):
                queued += 1
            else:
                skipped += 1
        self.message_user(request, f"Accepted {queryset.count()} application(s). Queued: {queued}, Held: {held}, Skipped: {skipped}.")

    @admin.action(description="Waitlist selected applications")
    def waitlist_selected(self, request, queryset):
        queued, held, skipped = 0, 0, 0
        for app in queryset:
            res = change_status(app, 'waitlisted', user=request.user, source='admin')
            if res['held']:
                held += 1
            elif res['email_result'] in ('queued', 'sent'):
                queued += 1
            else:
                skipped += 1
        self.message_user(request, f"Waitlisted {queryset.count()} application(s). Queued: {queued}, Held: {held}, Skipped: {skipped}.")

    @admin.action(description="Reject selected applications")
    def reject_selected(self, request, queryset):
        queued, held, skipped = 0, 0, 0
        for app in queryset:
            res = change_status(app, 'rejected', user=request.user, source='admin')
            if res['held']:
                held += 1
            elif res['email_result'] in ('queued', 'sent'):
                queued += 1
            else:
                skipped += 1
        self.message_user(request, f"Rejected {queryset.count()} application(s). Queued: {queued}, Held: {held}, Skipped: {skipped}.")

    @admin.action(description="Shortlist selected applications (sends invite)")
    def shortlist_selected(self, request, queryset):
        queued, skipped = 0, 0
        for app in queryset:
            res = change_status(app, 'shortlisted', user=request.user, source='admin')
            if res['email_result'] in ('queued', 'sent'):
                queued += 1
            else:
                skipped += 1
        self.message_user(request, f"Shortlisted {queryset.count()} application(s). Queued invites: {queued}, Skipped: {skipped}.")

    @admin.action(description="Resend interview booking link to shortlisted candidates")
    def resend_interview_links(self, request, queryset):
        shortlisted = queryset.filter(status='shortlisted')
        sent = 0
        for app in shortlisted:
            if send_interview_invite(app, resend=True) in ('sent', 'queued'):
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


@admin.register(ApplicationStatusChange)
class ApplicationStatusChangeAdmin(admin.ModelAdmin):
    list_display = ['application', 'old_status', 'new_status', 'changed_by', 'changed_at', 'source', 'email_sent']
    list_filter = ['source', 'email_sent', 'new_status']
    search_fields = ['application__name', 'application__email', 'note']
    readonly_fields = ['application', 'old_status', 'new_status', 'changed_by', 'changed_at', 'source', 'email_sent', 'note']

    def has_add_permission(self, request):
        return False


@admin.register(InterviewFeedback)
class InterviewFeedbackAdmin(admin.ModelAdmin):
    list_display = ['application', 'reviewer', 'recommendation', 'submitted_at']
    list_filter = ['recommendation']
    search_fields = ['application__name', 'reviewer__user__username']


@admin.register(InterviewTimeRequest)
class InterviewTimeRequestAdmin(admin.ModelAdmin):
    list_display = ['application', 'created_at', 'resolved']
    list_filter = ['resolved']
    search_fields = ['application__name', 'message']
