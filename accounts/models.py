from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class MemberProfile(models.Model):
    ROLE_CHOICES = [
        ('super_admin', 'Admin (Super Admin)'),
        ('core_team_lead', 'Admin (Core Team Lead)'),
        ('division_lead', 'Division Lead'),
        ('division_member', 'Member'),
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

    @property
    def is_admin_role(self):
        return bool(self.user.is_superuser or self.role in ('super_admin', 'core_team_lead'))

    @property
    def is_division_lead_role(self):
        return self.role == 'division_lead'

    @property
    def is_member_only(self):
        return not self.is_admin_role and not self.is_division_lead_role and self.role == 'division_member'

    @property
    def canonical_role(self):
        if self.is_admin_role:
            return 'Admin'
        if self.is_division_lead_role:
            return 'Division Lead'
        return 'Member'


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
        ('status_change', 'Status Change'),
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


class EmailOutbox(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('sending', 'Sending'),
        ('sent', 'Sent'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ]

    recipient = models.EmailField()
    subject = models.CharField(max_length=255)
    html_template = models.CharField(max_length=255)
    text_template = models.CharField(max_length=255, blank=True, null=True)
    context = models.JSONField(default=dict, blank=True)
    email_type = models.CharField(max_length=50)
    dedup_key = models.CharField(max_length=150, unique=True, null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    attempts = models.PositiveIntegerField(default=0)
    max_attempts = models.PositiveIntegerField(default=3)
    send_after = models.DateTimeField(default=timezone.now)
    last_error = models.TextField(blank=True)
    attachments = models.JSONField(default=list, blank=True)
    application = models.ForeignKey(
        'applications.Application',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='outbox_emails'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['send_after', 'created_at']
        indexes = [
            models.Index(fields=['status', 'send_after']),
        ]

    def __str__(self):
        return f'[{self.status.upper()}] {self.email_type} to {self.recipient} (Attempts: {self.attempts}/{self.max_attempts})'


class EmailLog(models.Model):
    STATUS_CHOICES = [
        ('sent', 'Sent'),
        ('failed', 'Failed'),
    ]

    outbox = models.ForeignKey(
        EmailOutbox,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='logs'
    )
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
    provider_message_id = models.CharField(max_length=255, blank=True, default='')
    bounce_type = models.CharField(
        max_length=20,
        blank=True,
        default='',
        choices=[('hard', 'Hard Bounce'), ('soft', 'Soft Bounce'), ('spam', 'Spam Complaint')]
    )
    bounced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'[{self.status.upper()}] {self.email_type} to {self.recipient}'


class EmailSuppression(models.Model):
    REASON_CHOICES = [
        ('unsubscribe', 'Unsubscribed'),
        ('hard_bounce', 'Hard Bounce'),
        ('spam', 'Spam Complaint'),
        ('blocked', 'Blocked'),
    ]

    email = models.EmailField(unique=True)
    reason = models.CharField(max_length=30, choices=REASON_CHOICES, default='unsubscribe')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.email} ({self.get_reason_display()})'

