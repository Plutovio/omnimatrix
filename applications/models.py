from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Application(models.Model):
    YEAR_CHOICES = [
        ('1', '1st Year'),
        ('2', '2nd Year'),
        ('3', '3rd Year'),
        ('4', '4th Year'),
        ('other', 'Other'),
    ]
    BRANCH_CHOICES = [
        ('cse', 'CSE'),
        ('chemical', 'Chemical'),
        ('mechanical', 'Mechanical'),
        ('ece', 'ECE'),
        ('civil', 'Civil'),
        ('eee', 'EEE'),
        ('it', 'IT'),
        ('aids', 'AI/DS'),
        ('other', 'Other'),
    ]
    STATUS_CHOICES = [
        ('new', 'New'),
        ('reviewed', 'Under Review'),
        ('shortlisted', 'Shortlisted'),
        ('waitlisted', 'Waitlisted'),
        ('accepted', 'Accepted'),
        ('rejected', 'Declined'),
    ]
    DECISION_STATE_CHOICES = [
        ('none', 'None'),
        ('held', 'Held'),
        ('released', 'Released'),
    ]
    EMAIL_STATUS_CHOICES = [
        ('ok', 'OK'),
        ('bounced', 'Bounced'),
        ('complained', 'Spam Complaint'),
    ]

    name = models.CharField(max_length=200)
    email = models.EmailField(blank=True, default='')
    year = models.CharField(max_length=10, choices=YEAR_CHOICES)
    branch = models.CharField(max_length=20, choices=BRANCH_CHOICES)
    branch_other = models.CharField(max_length=100, blank=True)
    why_join = models.TextField()
    skills = models.TextField(blank=True, help_text='Comma-separated skills')
    skills_other = models.CharField(max_length=200, blank=True)
    skill_levels = models.JSONField(default=dict, blank=True, help_text='Dict of skill_key: level (Beginner/Intermediate/Advanced)')
    submitted_at = models.DateTimeField(default=timezone.now)

    # Workflow & Status
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    status_changed_at = models.DateTimeField(default=timezone.now)
    decision_state = models.CharField(max_length=20, choices=DECISION_STATE_CHOICES, default='none')
    status_before_hold = models.CharField(max_length=20, blank=True, default='')

    # Candidate-facing notes vs internal notes
    feedback_message = models.TextField(blank=True, default='', help_text='Shown to the candidate in the email')
    notes = models.TextField(blank=True, help_text='Internal staff notes only')

    assigned_division = models.ForeignKey(
        'community.Division',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_applications',
        help_text='Division assigned upon acceptance'
    )

    # Verification & Email health
    email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    email_status = models.CharField(max_length=20, choices=EMAIL_STATUS_CHOICES, default='ok')

    # Privacy & Consent
    consent_at = models.DateTimeField(null=True, blank=True)
    anonymized_at = models.DateTimeField(null=True, blank=True)

    # Honeypot
    website = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['-submitted_at']

    def __str__(self):
        return f'{self.name} ({self.get_year_display()} {self.get_branch_display()}) - {self.get_status_display()}'

    def save(self, *args, **kwargs):
        if self.pk:
            old = Application.objects.filter(pk=self.pk).values('status').first()
            if old and old['status'] != self.status:
                self.status_changed_at = timezone.now()
        super().save(*args, **kwargs)


class ApplicationStatusChange(models.Model):
    SOURCE_CHOICES = [
        ('portal', 'Portal'),
        ('admin', 'Admin'),
        ('bulk', 'Bulk Action'),
        ('system', 'System'),
    ]

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='status_changes')
    old_status = models.CharField(max_length=20)
    new_status = models.CharField(max_length=20)
    changed_by = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True)
    changed_at = models.DateTimeField(default=timezone.now)
    source = models.CharField(max_length=20, choices=SOURCE_CHOICES, default='portal')
    email_sent = models.BooleanField(default=False)
    note = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['-changed_at']

    def __str__(self):
        return f'{self.application.name}: {self.old_status} -> {self.new_status} ({self.source}) at {self.changed_at}'


class InterviewSlot(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='interview_slots',
                                    null=True, blank=True,
                                    help_text='Booked candidate (null if unbooked)')
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    location_or_link = models.CharField(max_length=300, default='Omnimatrix Lab / Google Meet',
                                        help_text='Physical room or video meeting link')
    reviewer = models.ForeignKey('accounts.MemberProfile', on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name='interview_slots')
    is_booked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['start_time']

    def __str__(self):
        status = f"Booked by {self.application.name}" if self.is_booked and self.application else "Available"
        return f'{self.start_time.strftime("%b %d, %H:%M")} - {self.end_time.strftime("%H:%M")} [{status}]'

    def clean(self):
        if self.start_time and self.end_time:
            if self.start_time >= self.end_time:
                raise ValidationError("Slot start time must be before end time.")
            if self.reviewer:
                qs = InterviewSlot.objects.filter(
                    reviewer=self.reviewer,
                    start_time__lt=self.end_time,
                    end_time__gt=self.start_time
                )
                if self.pk:
                    qs = qs.exclude(pk=self.pk)
                if qs.exists():
                    raise ValidationError(f"This slot overlaps with an existing slot for reviewer {self.reviewer}.")


class InterviewFeedback(models.Model):
    RECOMMENDATION_CHOICES = [
        ('strong_yes', 'Strong Yes'),
        ('yes', 'Yes'),
        ('no', 'No'),
        ('strong_no', 'Strong No'),
    ]

    slot = models.OneToOneField(InterviewSlot, on_delete=models.CASCADE, related_name='feedback', null=True, blank=True)
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='interview_feedbacks')
    reviewer = models.ForeignKey('accounts.MemberProfile', on_delete=models.SET_NULL, null=True, blank=True)
    scores = models.JSONField(default=dict, blank=True, help_text='Criteria scoring (technical, communication, attitude, etc.)')
    recommendation = models.CharField(max_length=20, choices=RECOMMENDATION_CHOICES)
    notes = models.TextField(blank=True, help_text='Internal feedback notes')
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-submitted_at']

    def __str__(self):
        return f"Feedback for {self.application.name} by {self.reviewer}: {self.get_recommendation_display()}"


class InterviewTimeRequest(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='time_requests')
    message = models.TextField(help_text='Candidate explanation of time conflicts')
    created_at = models.DateTimeField(auto_now_add=True)
    resolved = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Time request by {self.application.name} ({'Resolved' if self.resolved else 'Open'})"
