from django import forms
from django.contrib import admin
from django.utils import timezone
from import_export import resources
from import_export.admin import ExportActionModelAdmin
from .models import Query, FAQ


class QueryAdminForm(forms.ModelForm):
    class Meta:
        model = Query
        fields = '__all__'

    def clean(self):
        cleaned = super().clean()
        is_public_requested = cleaned.get('is_public_requested')
        is_public_published = cleaned.get('is_public_published')
        public_question = (cleaned.get('public_question') or '').strip()

        if is_public_published and not is_public_requested:
            self.add_error(
                'is_public_published',
                'Cannot publish a query when the asker did not opt in to making it public (is_public_requested is False).',
            )
        if is_public_published and not public_question:
            self.add_error(
                'public_question',
                'Please enter a sanitised public question before publishing this query.',
            )
        return cleaned


class QueryResource(resources.ModelResource):
    class Meta:
        model = Query
        fields = (
            'reference_id', 'name', 'email', 'category', 'subject', 'message',
            'year', 'branch', 'is_public_requested', 'is_public_published',
            'public_question', 'status', 'assigned_to', 'public_answer',
            'internal_notes', 'answered_by', 'answered_at', 'created_at',
        )


@admin.register(Query)
class QueryAdmin(ExportActionModelAdmin):
    form = QueryAdminForm
    resource_class = QueryResource
    list_display = [
        'reference_id', 'subject', 'name', 'email', 'category',
        'status', 'assigned_to', 'is_public_requested', 'is_public_published', 'created_at',
    ]
    list_filter = ['status', 'category', 'is_public_requested', 'is_public_published', 'assigned_to']
    search_fields = ['reference_id', 'name', 'email', 'subject', 'message', 'public_question', 'public_answer']
    readonly_fields = ['reference_id', 'created_at', 'answered_at', 'website']
    actions = ['mark_in_progress', 'mark_answered', 'mark_closed']
    fieldsets = [
        ('Query Details', {
            'fields': ['reference_id', 'name', 'email', 'category', 'subject', 'message', 'year', 'branch', 'created_at'],
        }),
        ('Visibility & Triage', {
            'fields': ['status', 'assigned_to', 'is_public_requested', 'is_public_published', 'public_question'],
            'description': 'Publishing is only allowed when the asker opted in (is_public_requested=True) and a sanitised public question is provided.',
        }),
        ('Reply & Notes', {
            'fields': ['public_answer', 'answered_by', 'answered_at', 'internal_notes'],
        }),
        ('Bot Protection', {
            'classes': ['collapse'],
            'fields': ['website'],
        }),
    ]

    @admin.action(description='Mark selected queries as In Progress')
    def mark_in_progress(self, request, queryset):
        count = queryset.update(status='in_progress')
        self.message_user(request, f'{count} query/queries marked In Progress.')

    @admin.action(description='Mark selected queries as Answered')
    def mark_answered(self, request, queryset):
        count = queryset.update(status='answered', answered_by=request.user, answered_at=timezone.now())
        self.message_user(request, f'{count} query/queries marked Answered.')

    @admin.action(description='Close selected queries')
    def mark_closed(self, request, queryset):
        count = queryset.update(status='closed')
        self.message_user(request, f'{count} query/queries closed.')


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ['question', 'category', 'order', 'is_published', 'updated_at']
    list_editable = ['category', 'order', 'is_published']
    list_filter = ['category', 'is_published']
    search_fields = ['question', 'answer']
