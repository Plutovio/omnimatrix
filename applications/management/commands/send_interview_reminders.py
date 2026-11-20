from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from applications.models import InterviewSlot
from applications.emails import build_booking_link, get_reviewer_display_name
from core.services import send_templated_email
from accounts.models import EmailLog


class Command(BaseCommand):
    help = "Dispatches interview slot reminders ~24 hours and ~1 hour before scheduled time. Idempotent."

    def handle(self, *args, **options):
        now = timezone.now()
        reminders_sent = 0

        booked_slots = InterviewSlot.objects.filter(
            is_booked=True,
            application__isnull=False
        ).select_related('application', 'reviewer')

        # 1. 24-hour reminder window: between 23h and 25h from now
        t24_start = now + timedelta(hours=23)
        t24_end = now + timedelta(hours=25)
        slots_24h = booked_slots.filter(start_time__gte=t24_start, start_time__lte=t24_end)

        for slot in slots_24h:
            app = slot.application
            if not app or not app.email:
                continue

            dedup_key = f"reminder_24h:{slot.id}:{app.id}"
            if EmailLog.objects.filter(dedup_key=dedup_key, status='sent').exists():
                continue

            local_start = timezone.localtime(slot.start_time)
            local_end = timezone.localtime(slot.end_time)
            slot_date_str = local_start.strftime("%A, %B %d, %Y")
            slot_time_str = f"{local_start.strftime('%I:%M %p')} - {local_end.strftime('%I:%M %p')}"
            first_name = app.name.split()[0] if app.name else 'Candidate'
            reviewer_name = get_reviewer_display_name(slot.reviewer)
            booking_link = build_booking_link(app)

            context = {
                'first_name': first_name,
                'application': app,
                'slot': slot,
                'slot_date_str': slot_date_str,
                'slot_time_str': slot_time_str,
                'timing_label': f"tomorrow ({slot_time_str})",
                'reviewer_name': reviewer_name,
                'booking_link': booking_link,
            }

            sent = send_templated_email(
                recipient=app.email,
                subject=f"Reminder: Omnimatrix Interview Tomorrow ({slot_time_str})",
                html_template="emails/interview_reminder.html",
                text_template="emails/interview_reminder.txt",
                context=context,
                email_type='interview_reminder_24h',
                dedup_key=dedup_key,
                application=app,
            )
            if sent:
                reminders_sent += 1
                self.stdout.write(self.style.SUCCESS(f"Sent 24h reminder to {app.name} ({app.email}) for slot {slot.id}"))

        # 2. 1-hour reminder window: between 45m and 75m from now
        t1_start = now + timedelta(minutes=45)
        t1_end = now + timedelta(minutes=75)
        slots_1h = booked_slots.filter(start_time__gte=t1_start, start_time__lte=t1_end)

        for slot in slots_1h:
            app = slot.application
            if not app or not app.email:
                continue

            dedup_key = f"reminder_1h:{slot.id}:{app.id}"
            if EmailLog.objects.filter(dedup_key=dedup_key, status='sent').exists():
                continue

            local_start = timezone.localtime(slot.start_time)
            local_end = timezone.localtime(slot.end_time)
            slot_date_str = local_start.strftime("%A, %B %d, %Y")
            slot_time_str = f"{local_start.strftime('%I:%M %p')} - {local_end.strftime('%I:%M %p')}"
            first_name = app.name.split()[0] if app.name else 'Candidate'
            reviewer_name = get_reviewer_display_name(slot.reviewer)
            booking_link = build_booking_link(app)

            context = {
                'first_name': first_name,
                'application': app,
                'slot': slot,
                'slot_date_str': slot_date_str,
                'slot_time_str': slot_time_str,
                'timing_label': f"in about 1 hour ({slot_time_str})",
                'reviewer_name': reviewer_name,
                'booking_link': booking_link,
            }

            sent = send_templated_email(
                recipient=app.email,
                subject=f"Reminder: Omnimatrix Interview in ~1 Hour ({slot_time_str})",
                html_template="emails/interview_reminder.html",
                text_template="emails/interview_reminder.txt",
                context=context,
                email_type='interview_reminder_1h',
                dedup_key=dedup_key,
                application=app,
            )
            if sent:
                reminders_sent += 1
                self.stdout.write(self.style.SUCCESS(f"Sent 1h reminder to {app.name} ({app.email}) for slot {slot.id}"))

        self.stdout.write(self.style.SUCCESS(f"Interview reminder run complete. Total sent: {reminders_sent}"))
