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

    skills = forms.MultipleChoiceField(
        choices=SKILL_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False,
        label='Skills / Interests',
    )

    consent = forms.BooleanField(
        required=True,
        label='I agree to Omnimatrix storing my details to process my application.',
        error_messages={'required': 'You must agree to Omnimatrix storing your details to apply.'}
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

    def clean_skills(self):
        return ','.join(self.cleaned_data.get('skills', []))

    def clean(self):
        cleaned_data = super().clean()
        # Honeypot check
        if cleaned_data.get('website'):
            raise forms.ValidationError('Bot submission detected.')
        return cleaned_data

