from datetime import timedelta
from django import forms
from django.utils import timezone
from applications.models import Application
from .models import Query


class QueryForm(forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput())
    year = forms.ChoiceField(
        choices=[('', 'Select your year (optional)')] + list(Application.YEAR_CHOICES),
        required=False,
    )
    branch = forms.ChoiceField(
        choices=[('', 'Select your branch (optional)')] + list(Application.BRANCH_CHOICES),
        required=False,
    )
    is_public_requested = forms.BooleanField(
        required=False,
        initial=False,
        label='Make this query & answer public (only your first name and category will be shown).',
    )

    class Meta:
        model = Query
        fields = [
            'name', 'email', 'category', 'subject', 'message',
            'year', 'branch', 'is_public_requested', 'website',
        ]
        error_messages = {
            'name': {'required': 'Please enter your full name.'},
            'email': {'required': 'Please enter your email address.'},
            'category': {'required': 'Please choose a category.'},
            'subject': {'required': 'Please enter a subject for your query.'},
            'message': {'required': 'Please enter your question or message.'},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['category'].choices = [('', 'Select a category')] + list(Query.CATEGORY_CHOICES)

    def clean_email(self):
        return (self.cleaned_data.get('email') or '').strip().lower()

    def clean_subject(self):
        return (self.cleaned_data.get('subject') or '').strip()

    def clean_message(self):
        msg = (self.cleaned_data.get('message') or '').strip()
        if not msg:
            raise forms.ValidationError('Please enter your question or message.')
        if len(msg) > Query.MAX_MESSAGE_LENGTH:
            raise forms.ValidationError(f'Message must be {Query.MAX_MESSAGE_LENGTH} characters or fewer.')
        return msg

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('website'):
            raise forms.ValidationError('Spam submission detected.')

        email = cleaned.get('email')
        subject = cleaned.get('subject')
        if email and subject:
            cutoff = timezone.now() - timedelta(hours=1)
            if Query.objects.filter(email__iexact=email, subject__iexact=subject, created_at__gte=cutoff).exists():
                self.add_error('subject', 'You already submitted a query with this subject recently. Please wait before resending.')
        return cleaned
