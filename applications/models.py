from django.db import models
from django.utils import timezone


class Application(models.Model):
    YEAR_CHOICES = [
        ('1', '1st Year'),
        ('2', '2nd Year'),
        ('3', '3rd Year'),
        ('4', '4th Year'),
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
        ('reviewed', 'Reviewed'),
        ('shortlisted', 'Shortlisted'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
    ]

    name = models.CharField(max_length=200)
    email = models.EmailField(blank=True, default='')
    year = models.CharField(max_length=1, choices=YEAR_CHOICES)
    branch = models.CharField(max_length=20, choices=BRANCH_CHOICES)
    branch_other = models.CharField(max_length=100, blank=True)
    why_join = models.TextField()
    skills = models.TextField(blank=True, help_text='Comma-separated skills')
    skills_other = models.CharField(max_length=200, blank=True)
    skill_levels = models.JSONField(default=dict, blank=True, help_text='Dict of skill_key: level (Beginner/Intermediate/Advanced)')
    submitted_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='new')
    status_changed_at = models.DateTimeField(default=timezone.now)
    assigned_division = models.ForeignKey(
        'community.Division',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_applications',
        help_text='Division assigned upon acceptance'
    )
    notes = models.TextField(blank=True)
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

