from datetime import datetime, timedelta
from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string
from django.utils import timezone
from django.conf import settings
from applications.models import Application, InterviewSlot
from applications.emails import build_booking_link
from core.models import SiteConfig


class Command(BaseCommand):
    help = "Renders an email template to the terminal with sample or application data."

    def add_arguments(self, parser):
        parser.add_argument('template_name', type=str, help="Template name (e.g. shortlisted, accepted, rejected, reviewed, interview_confirmation, interview_cancellation, interview_reminder, or full filename)")
        parser.add_argument('--application', type=int, help="Optional Application ID to populate real candidate data", default=None)

    def handle(self, *args, **options):
        tpl = options['template_name'].strip()
        app_id = options.get('application')

        name_map = {
            'shortlisted': 'emails/application_shortlisted.html',
            'accepted': 'emails/application_accepted.html',
            'rejected': 'emails/application_rejected.html',
            'reviewed': 'emails/application_reviewed.html',
            'confirmation': 'emails/interview_confirmation.html',
            'interview_confirmation': 'emails/interview_confirmation.html',
            'cancellation': 'emails/interview_cancellation.html',
            'interview_cancellation': 'emails/interview_cancellation.html',
            'reviewer': 'emails/interview_reviewer_notification.html',
            'interview_reviewer_notification': 'emails/interview_reviewer_notification.html',
            'reminder': 'emails/interview_reminder.html',
            'interview_reminder': 'emails/interview_reminder.html',
        }

        html_template = name_map.get(tpl, tpl if tpl.startswith('emails/') else f'emails/{tpl}')
        if not html_template.endswith('.html'):
            html_template += '.html'
        text_template = html_template.replace('.html', '.txt')

        app = None
        if app_id:
            try:
                app = Application.objects.get(pk=app_id)
            except Application.DoesNotExist:
                raise CommandError(f"Application with ID {app_id} does not exist.")
        else:
            app = Application.objects.first()

        first_name = app.name.split()[0] if (app and app.name) else 'Alex'
        booking_link = build_booking_link(app) if app else 'http://127.0.0.1:8008/apply/interview/book/sample-token/'

        try:
            config = SiteConfig.get_solo()
        except Exception:
            config = None

        sample_slot = InterviewSlot.objects.filter(is_booked=True).first()
        if not sample_slot:
            now = timezone.now()
            sample_slot = InterviewSlot(
                start_time=now + timedelta(days=2, hours=10),
                end_time=now + timedelta(days=2, hours=10, minutes=30),
                location_or_link='Omnimatrix Lab / Google Meet: https://meet.google.com/xyz-abc',
            )

        local_start = timezone.localtime(sample_slot.start_time)
        local_end = timezone.localtime(sample_slot.end_time)
        slot_date_str = local_start.strftime("%A, %B %d, %Y")
        slot_time_str = f"{local_start.strftime('%I:%M %p')} - {local_end.strftime('%I:%M %p')}"

        context = {
            'site_url': getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008'),
            'club_name': 'Omnimatrix',
            'tagline': "Build What's Next",
            'first_name': first_name,
            'application': app,
            'booking_link': booking_link,
            'assigned_division_name': app.assigned_division.name if (app and app.assigned_division) else 'Robotics & Autonomous Systems',
            'whatsapp_group_url': getattr(config, 'whatsapp_group_url', '') or 'https://chat.whatsapp.com/OmnimatrixCohort2027',
            'discord_invite_url': getattr(config, 'discord_invite_url', '') or 'https://discord.gg/omnimatrix',
            'orientation_date': getattr(config, 'orientation_date', '') or 'Saturday, Nov 28 • 5:00 PM IST',
            'contact_email': getattr(config, 'onboarding_contact_email', '') or 'recruitment@omnimatrix.club',
            'slot': sample_slot,
            'slot_date_str': slot_date_str,
            'slot_time_str': slot_time_str,
            'is_reschedule': False,
            'old_slot_time': None,
            'reviewer_name': 'Dr. Marcus Vance (AI Research Lead)',
            'ics_url': 'http://127.0.0.1:8008/apply/interview/download-ics/sample-token/',
            'cancelled_by': 'staff',
            'is_shortlisted': True,
            'event_label': 'Booked',
            'candidate_name': app.name if app else 'Alex Rivera',
            'candidate_email': app.email if app else 'alex@example.com',
            'candidate_branch': app.get_branch_display() if app else 'CSE',
            'candidate_year': app.year if app else '2',
            'timing_label': f"tomorrow ({slot_time_str})",
        }

        self.stdout.write(self.style.NOTICE(f"\n==================== PLAIN TEXT PREVIEW ({text_template}) ===================="))
        try:
            text_rendered = render_to_string(text_template, context)
            self.stdout.write(text_rendered)
        except Exception as e:
            self.stdout.write(self.style.WARNING(f"Plain text template not found or error: {e}"))

        self.stdout.write(self.style.NOTICE(f"\n==================== HTML SOURCE PREVIEW ({html_template}) ===================="))
        try:
            html_rendered = render_to_string(html_template, context)
            self.stdout.write(html_rendered[:1500] + "\n...[truncated HTML for console]...")
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error rendering HTML template: {e}"))
