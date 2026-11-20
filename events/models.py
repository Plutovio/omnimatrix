from django.db import models
from django.utils.text import slugify
from django.utils import timezone
from core.utils import get_unique_slug


class EventType(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(unique=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.name)
        super().save(*args, **kwargs)


class Event(models.Model):
    STATUS_CHOICES = [
        ('upcoming', 'Upcoming'),
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
    ]
    SELECTION_STATUS_CHOICES = [
        ('na', 'N/A'),
        ('applied', 'Applied'),
        ('selected', 'Selected'),
        ('not_selected', 'Not Selected'),
        ('pending', 'Pending'),
    ]

    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    event_type = models.ForeignKey(EventType, on_delete=models.SET_NULL, null=True, related_name='events')
    date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=200)
    description = models.TextField()
    organizers = models.CharField(max_length=300, blank=True)
    registration_deadline = models.DateField(null=True, blank=True)
    omnimatrix_teams = models.PositiveIntegerField(default=0)
    omnimatrix_participants = models.PositiveIntegerField(default=0)
    selection_status = models.CharField(max_length=20, choices=SELECTION_STATUS_CHOICES, default='na')
    results_text = models.TextField(blank=True)
    registration_link = models.URLField(blank=True)
    registration_open = models.BooleanField(default=False, help_text='Show Register button on website')
    max_capacity = models.PositiveIntegerField(default=0, help_text='Maximum attendees allowed (0 for unlimited)')
    allow_waitlist = models.BooleanField(default=True, help_text='Automatically waitlist applicants if over capacity')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='upcoming')
    cover_image = models.ImageField(upload_to='events/covers/', blank=True, null=True)
    featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['date']

    def __str__(self):
        return self.name

    @property
    def confirmed_registrations_count(self):
        return self.registrations.filter(status='confirmed').count()

    @property
    def waitlisted_registrations_count(self):
        return self.registrations.filter(status='waitlisted').count()

    @property
    def spots_remaining(self):
        if self.max_capacity <= 0:
            return None
        return max(0, self.max_capacity - self.confirmed_registrations_count)

    @property
    def is_full(self):
        if self.max_capacity <= 0:
            return False
        return self.confirmed_registrations_count >= self.max_capacity

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.name)
        self.status = self.suggest_status()
        super().save(*args, **kwargs)

    def suggest_status(self):
        today = timezone.now().date()
        if self.end_date:
            if today < self.date:
                return 'upcoming'
            elif self.date <= today <= self.end_date:
                return 'ongoing'
            else:
                return 'completed'
        else:
            if today < self.date:
                return 'upcoming'
            else:
                return 'completed'


def sync_event_statuses():
    today = timezone.now().date()
    Event.objects.filter(status='upcoming', end_date__isnull=False, end_date__lt=today).update(status='completed')
    Event.objects.filter(status='upcoming', end_date__isnull=True, date__lt=today).update(status='completed')
    Event.objects.filter(status='upcoming', end_date__isnull=False, date__lte=today, end_date__gte=today).update(status='ongoing')


class EventAnnouncement(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='announcements')
    title = models.CharField(max_length=200)
    text = models.TextField()
    date = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return f'{self.event.name} - {self.title}'


class EventPhoto(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='events/photos/')
    caption = models.CharField(max_length=200, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order']

    def __str__(self):
        return f'{self.event.name} - Photo {self.order}'


class Competition(models.Model):
    LEVEL_CHOICES = [
        ('national', 'National'),
        ('international', 'International'),
    ]
    STATUS_CHOICES = [
        ('upcoming', 'Upcoming'),
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
    ]

    title = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    theme = models.CharField(max_length=200, default='Sorting Systems')
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default='national')
    track = models.ForeignKey('community.Division', on_delete=models.SET_NULL, null=True, blank=True,
                               related_name='competitions',
                               help_text='Track/Division (Robotics, AI/ML, etc.)')
    month_window = models.CharField(max_length=100, blank=True, help_text='e.g. December 2026, January 2027')
    deadline = models.DateTimeField(null=True, blank=True, help_text='Submission / Registration Deadline')
    short_description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='upcoming',
                              help_text='Manual override status wins')
    team_lead = models.ForeignKey('community.TeamMember', on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='led_competitions')
    members = models.ManyToManyField('community.TeamMember', through='CompetitionTeamMember',
                                     related_name='participated_competitions', blank=True)
    linked_project = models.ForeignKey('projects.Project', on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name='competitions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['deadline', '-created_at']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = get_unique_slug(self, self.title)
        super().save(*args, **kwargs)

    @property
    def is_deadline_within_7_days(self):
        if not self.deadline:
            return False
        diff = self.deadline - timezone.now()
        return 0 <= diff.total_seconds() <= 7 * 86400

    @property
    def is_deadline_passed(self):
        if not self.deadline:
            return False
        return timezone.now() > self.deadline


class CompetitionTeamMember(models.Model):
    competition = models.ForeignKey(Competition, on_delete=models.CASCADE, related_name='team_roster')
    member = models.ForeignKey('community.TeamMember', on_delete=models.CASCADE, related_name='competition_roles')
    role = models.CharField(max_length=150, help_text='Role in competition (e.g. Mechanical Lead, Algorithm Specialist)')

    class Meta:
        unique_together = ('competition', 'member')

    def __str__(self):
        return f'{self.member.name} ({self.role}) in {self.competition.title}'


class EventRegistration(models.Model):
    STATUS_CHOICES = [
        ('confirmed', 'Confirmed'),
        ('waitlisted', 'Waitlisted'),
        ('cancelled', 'Cancelled'),
        ('attended', 'Attended'),
    ]

    YEAR_CHOICES = [
        ('1', '1st Year'),
        ('2', '2nd Year'),
        ('3', '3rd Year'),
        ('4', '4th Year'),
        ('other', 'Other'),
    ]

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name='registrations')
    name = models.CharField(max_length=200)
    email = models.EmailField()
    college = models.CharField(max_length=200, blank=True)
    year = models.CharField(max_length=10, choices=YEAR_CHOICES, default='1')
    branch = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='confirmed')
    registered_at = models.DateTimeField(auto_now_add=True)
    website = models.CharField(max_length=100, blank=True)  # Honeypot

    class Meta:
        ordering = ['registered_at']
        unique_together = ('event', 'email')

    def __str__(self):
        return f'{self.name} ({self.email}) - {self.event.name} [{self.get_status_display()}]'


def promote_waitlisted_registrations(event):
    if event.max_capacity <= 0:
        return
    from django.db import transaction
    with transaction.atomic():
        locked_event = Event.objects.select_for_update().get(pk=event.pk)
        confirmed_count = EventRegistration.objects.filter(event=locked_event, status='confirmed').count()
        available_spots = locked_event.max_capacity - confirmed_count
        if available_spots > 0:
            to_promote = list(EventRegistration.objects.filter(
                event=locked_event, status='waitlisted'
            ).order_by('registered_at')[:available_spots])
            for reg in to_promote:
                reg.status = 'confirmed'
                reg.save(update_fields=['status'])
                from core.services import send_templated_email
                send_templated_email(
                    recipient=reg.email,
                    subject=f"Registration Confirmed: {locked_event.name} - Omnimatrix",
                    html_template="emails/event_registration_confirmation.html",
                    context={'registration': reg, 'event': locked_event},
                    email_type='event_registration',
                    dedup_key=f'event_promoted_{reg.id}',
                )


from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver


@receiver(post_delete, sender=EventRegistration)
def on_registration_deleted(sender, instance, **kwargs):
    if instance.status == 'confirmed':
        promote_waitlisted_registrations(instance.event)


@receiver(post_save, sender=EventRegistration)
def on_registration_saved(sender, instance, created, **kwargs):
    if not created and instance.status == 'cancelled':
        promote_waitlisted_registrations(instance.event)


