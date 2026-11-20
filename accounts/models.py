from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class MemberProfile(models.Model):
    ROLE_CHOICES = [
        ('super_admin', 'Super Admin / Founder'),
        ('core_team_lead', 'Core Team Lead'),
        ('division_member', 'Division Member'),
        ('content_contributor', 'Content Contributor'),
        ('application_reviewer', 'Application Reviewer'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='member_profile')
    role = models.CharField(max_length=30, choices=ROLE_CHOICES, default='division_member')
    division = models.ForeignKey('community.Division', on_delete=models.SET_NULL, null=True, blank=True)
    team_member = models.OneToOneField('community.TeamMember', on_delete=models.SET_NULL, null=True, blank=True)
    photo = models.ImageField(upload_to='accounts/photos/', blank=True, null=True)
    bio = models.TextField(blank=True)
    linkedin_url = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    must_change_password = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Member Profile'

    def __str__(self):
        return f'{self.user.username} ({self.get_role_display()})'

    def get_division_name(self):
        return self.division.name if self.division else 'General'


class LoginAttempt(models.Model):
    ip_address = models.GenericIPAddressField()
    username = models.CharField(max_length=150)
    timestamp = models.DateTimeField(auto_now_add=True)
    success = models.BooleanField(default=False)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f'{self.username} from {self.ip_address} at {self.timestamp}'


class ActivityLog(models.Model):
    ACTION_CHOICES = [
        ('create', 'Created'),
        ('edit', 'Edited'),
        ('delete', 'Deleted'),
        ('login', 'Logged In'),
        ('logout', 'Logged Out'),
        ('review', 'Reviewed Application'),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    model_name = models.CharField(max_length=100, blank=True)
    object_id = models.CharField(max_length=50, blank=True)
    object_repr = models.CharField(max_length=300, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    details = models.TextField(blank=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f'{self.user} {self.action} {self.model_name} at {self.timestamp}'


class EmailLog(models.Model):
    STATUS_CHOICES = [
        ('sent', 'Sent'),
        ('failed', 'Failed'),
    ]

    recipient = models.EmailField()
    subject = models.CharField(max_length=255)
    email_type = models.CharField(max_length=50)
    dedup_key = models.CharField(max_length=150, unique=True, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='sent')
    error_message = models.TextField(blank=True)
    application = models.ForeignKey(
        'applications.Application',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='email_logs'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.status.upper()}] {self.email_type} to {self.recipient}'

