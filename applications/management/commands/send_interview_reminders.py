import datetime
from django.core.management.base import BaseCommand
from django.utils import timezone
from applications.models import InterviewSlot
from applications.emails import send_interview_reminder


class Command(BaseCommand):
    help = 'Scans booked interview slots starting within 24-hour and 1-hour windows and enqueues reminders.'

    def handle(self, *args, **options):
        now = timezone.now()
        reminded_count = 0

        # 24-hour window: start_time between now + 23h and now + 25h
        t24_min = now + datetime.timedelta(hours=23)
        t24_max = now + datetime.timedelta(hours=25)
        slots_24h = InterviewSlot.objects.filter(
            is_booked=True,
            application__isnull=False,
            start_time__gte=t24_min,
            start_time__lte=t24_max,
        )

        for slot in slots_24h:
            res = send_interview_reminder(slot, window='24h')
            if res in ('queued', 'sent'):
                reminded_count += 1
                self.stdout.write(f"Enqueued 24h reminder for slot #{slot.id} ({slot.application.email})")

        # 1-hour window: start_time between now + 45min and now + 75min
        t1_min = now + datetime.timedelta(minutes=45)
        t1_max = now + datetime.timedelta(minutes=75)
        slots_1h = InterviewSlot.objects.filter(
            is_booked=True,
            application__isnull=False,
            start_time__gte=t1_min,
            start_time__lte=t1_max,
        )

        for slot in slots_1h:
            res = send_interview_reminder(slot, window='1h')
            if res in ('queued', 'sent'):
                reminded_count += 1
                self.stdout.write(f"Enqueued 1h reminder for slot #{slot.id} ({slot.application.email})")

        self.stdout.write(self.style.SUCCESS(f"Finished scan. Enqueued {reminded_count} interview reminder(s)."))
