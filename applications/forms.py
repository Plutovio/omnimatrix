from django import forms
from .models import Application


class ApplicationForm(forms.ModelForm):
    SKILL_CHOICES = [
        ('python', 'Python'),
        ('ml_ai', 'Machine Learning / AI'),
        ('robotics', 'Robotics'),
        ('web_dev', 'Web Development'),
        ('embedded', 'Embedded Systems'),
        ('data_science', 'Data Science'),
        ('iot', 'IoT'),
        ('cad', 'CAD / Design'),
        ('arduino', 'Arduino / Raspberry Pi'),
        ('opencv', 'Computer Vision / OpenCV'),
        ('nlp', 'NLP'),
        ('research', 'Research & Writing'),
        ('other', 'Other'),
    ]

    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'placeholder': 'name@example.com'}),
        label='Email Address',
        error_messages={'required': 'Please enter your email address.'},
    )

    skills = forms.MultipleChoiceField(
        choices=SKILL_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label='Skills / Interests',
    )

    consent = forms.BooleanField(
        required=True,
        label='I agree to Omnimatrix storing my details to process my application.',
        error_messages={'required': 'You must agree to the Privacy Policy and Terms to apply.'}
    )

    class Meta:
        model = Application
        fields = ['name', 'email', 'year', 'branch', 'branch_other', 'why_join', 'skills', 'skills_other', 'website']
        widgets = {
            'email': forms.EmailInput(attrs={'placeholder': 'name@example.com'}),
            'why_join': forms.Textarea(attrs={'rows': 5, 'placeholder': 'Tell us why you want to join Omnimatrix and what you hope to build or learn...'}),
            'branch_other': forms.TextInput(attrs={'placeholder': 'Specify your branch if "Other"'}),
            'skills_other': forms.TextInput(attrs={'placeholder': 'Other skills not listed above'}),
            'website': forms.HiddenInput(),
        }
        labels = {
            'name': 'Full Name',
            'email': 'Email Address',
            'year': 'Current Year',
            'branch': 'Branch',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['year'].choices = list(Application.YEAR_CHOICES)
        self.fields['branch'].choices = list(Application.BRANCH_CHOICES)
        self.fields['name'].error_messages['required'] = 'Please enter your full name.'
        self.fields['year'].error_messages['required'] = 'Please select your academic year.'
        self.fields['branch'].error_messages['required'] = 'Please select your branch.'
        self.fields['why_join'].error_messages['required'] = 'Please tell us why you want to join Omnimatrix.'

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if not email:
            raise forms.ValidationError('Please enter your email address.')
        qs = Application.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('An application with this email address has already been submitted.')
        return email

    def clean_skills(self):
        return ','.join(self.cleaned_data.get('skills', []))

    def clean(self):
        cleaned_data = super().clean()
        # Honeypot check
        if cleaned_data.get('website'):
            raise forms.ValidationError('Bot submission detected.')

        # Conditional "Specify Branch" validation
        branch = cleaned_data.get('branch')
        branch_other = (cleaned_data.get('branch_other') or '').strip()
        if branch == 'other':
            if not branch_other:
                self.add_error('branch_other', 'Please specify your branch when selecting "Other".')
        else:
            cleaned_data['branch_other'] = ''

        return cleaned_data

