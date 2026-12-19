from django import forms
from .models import IdeaSubmission


class IdeaSubmissionForm(forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput)
    year = forms.CharField(
        required=True,
        error_messages={'required': 'Please select your academic year.'},
    )
    branch = forms.CharField(
        required=True,
        error_messages={'required': 'Please select your branch.'},
    )
    track = forms.CharField(
        required=True,
        error_messages={'required': 'Please select a domain track.'},
    )
    branch_other = forms.CharField(max_length=100, required=False)

    class Meta:
        model = IdeaSubmission
        fields = ['name', 'email', 'year', 'branch', 'branch_other', 'title', 'description', 'track']
        error_messages = {
            'name': {'required': 'Please enter your full name.'},
            'email': {'required': 'Please enter your email address.'},
            'title': {'required': 'Please give your idea a title.'},
            'description': {'required': 'Please describe your idea.'},
        }

    def clean_website(self):
        val = self.cleaned_data.get('website')
        if val:
            raise forms.ValidationError("Spam detected")
        return val

    def clean_email(self):
        return (self.cleaned_data.get('email') or '').strip().lower()

    def clean_branch(self):
        val = (self.cleaned_data.get('branch') or '').strip().lower()
        if not val:
            raise forms.ValidationError('Please select your branch.')
        valid = {c[0].lower(): c[0] for c in IdeaSubmission.BRANCH_CHOICES}
        if val in valid:
            return valid[val]
        for k, v in IdeaSubmission.BRANCH_CHOICES:
            if val == v.lower():
                return k
        raise forms.ValidationError('Please select a valid branch option.')

    def clean_track(self):
        val = (self.cleaned_data.get('track') or '').strip().lower()
        if not val:
            raise forms.ValidationError('Please select a domain track.')
        valid = {c[0].lower(): c[0] for c in IdeaSubmission.TRACK_CHOICES}
        if val in valid:
            return valid[val]
        for k, v in IdeaSubmission.TRACK_CHOICES:
            if val == v.lower():
                return k
        raise forms.ValidationError('Please select a valid domain track.')

    def clean_year(self):
        val = (self.cleaned_data.get('year') or '').strip().lower()
        if not val:
            raise forms.ValidationError('Please select your academic year.')
        valid = {str(c[0]).lower(): str(c[0]) for c in IdeaSubmission.YEAR_CHOICES}
        if val in valid:
            return valid[val]
        for k, v in IdeaSubmission.YEAR_CHOICES:
            if val == str(v).lower():
                return str(k)
        raise forms.ValidationError('Please select a valid academic year.')

    def clean(self):
        cleaned_data = super().clean()
        branch = cleaned_data.get('branch')
        branch_other = (cleaned_data.get('branch_other') or '').strip()
        if branch == 'other':
            if not branch_other:
                self.add_error('branch_other', 'Please specify your branch when selecting "Other".')
        else:
            cleaned_data['branch_other'] = ''
        return cleaned_data
