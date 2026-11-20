from django import forms
from .models import IdeaSubmission


class IdeaSubmissionForm(forms.ModelForm):
    website = forms.CharField(required=False, widget=forms.HiddenInput)
    branch = forms.CharField(required=True)
    track = forms.CharField(required=False)
    year = forms.CharField(required=False)

    class Meta:
        model = IdeaSubmission
        fields = ['name', 'email', 'year', 'branch', 'title', 'description', 'track']

    def clean_website(self):
        val = self.cleaned_data.get('website')
        if val:
            raise forms.ValidationError("Spam detected")
        return val

    def clean_branch(self):
        val = self.cleaned_data.get('branch', '').strip().lower()
        valid = {c[0].lower(): c[0] for c in IdeaSubmission.BRANCH_CHOICES}
        if val in valid:
            return valid[val]
        for k, v in IdeaSubmission.BRANCH_CHOICES:
            if val == v.lower():
                return k
        return 'other'

    def clean_track(self):
        val = self.cleaned_data.get('track', '').strip().lower()
        valid = {c[0].lower(): c[0] for c in IdeaSubmission.TRACK_CHOICES}
        if val in valid:
            return valid[val]
        for k, v in IdeaSubmission.TRACK_CHOICES:
            if val == v.lower():
                return k
        return 'other'

    def clean_year(self):
        val = self.cleaned_data.get('year', '').strip().lower()
        valid = {str(c[0]).lower(): str(c[0]) for c in IdeaSubmission.YEAR_CHOICES}
        if val in valid:
            return valid[val]
        for k, v in IdeaSubmission.YEAR_CHOICES:
            if val == str(v).lower():
                return str(k)
        return '1'
