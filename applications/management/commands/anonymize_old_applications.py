import datetime
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from applications.models import Application, InterviewSlot, InterviewFeedback, InterviewTimeRequest, ApplicationStatusChange
from accounts.models import EmailLog, EmailOutbox


class Command(BaseCommand):
    help = 'Anonymizes rejected (and non-accepted) applications older than the retention threshold for data privacy.'

    def add_arguments(self, parser):
        default_days = getattr(settings, 'APPLICATION_RETENTION_DAYS', 365)
        parser.add_argument(
            '--days',
            type=int,
            default=default_days,
            help=f'Retention threshold in days (default: {default_days}).',
        )
        parser.add_argument(
            '--apply',
            action='store_true',
            help='Execute changes in the database. Defaults to dry-run mode without modifying data.',
        )
        parser.add_argument(
            '--all-non-accepted',
            action='store_true',
            help='Include waitlisted/reviewed/new applications older than threshold, not just rejected.',
        )

    def handle(self, *args, **options):
        days = options['days']
        apply_changes = options['apply']
        all_non_accepted = options['all_non_accepted']

        cutoff = timezone.now() - datetime.timedelta(days=days)

        status_filter = ['rejected']
        if all_non_accepted:
            status_filter.extend(['waitlisted', 'reviewed', 'new'])

        qs = Application.objects.filter(
            status__in=status_filter,
            submitted_at__lte=cutoff,
            anonymized_at__isnull=True,
        )

        total_candidates = qs.count()

        if not apply_changes:
            self.stdout.write(self.style.WARNING(
                f"[DRY-RUN] Found {total_candidates} application(s) eligible for anonymization (older than {days} days, submitted <= {cutoff.date()})."
            ))
            self.stdout.write("Run with --apply to commit changes to the database.")
            return

        self.stdout.write(f"Anonymizing {total_candidates} application(s)...")

        with transaction.atomic():
            anonymized_count = 0
            for app in qs:
                # 1. Purge related feedbacks and time requests
                InterviewFeedback.objects.filter(application=app).delete()
                InterviewTimeRequest.objects.filter(application=app).delete()

                # 2. Detach slots
                InterviewSlot.objects.filter(application=app).update(application=None, is_booked=False)

                # 3. Clean EmailLogs
                EmailLog.objects.filter(application=app).update(recipient='anonymized@omnimatrix.club')

                # 4. Delete Outbox rows
                EmailOutbox.objects.filter(application=app).delete()

                # 5. Clear free-text in status changes
                ApplicationStatusChange.objects.filter(application=app).update(note='[Anonymized per data retention policy]')

                # 6. Blank application PII
                app.name = f"Applicant #{app.id} (Anonymized)"
                app.email = ''
                app.why_join = '[Anonymized]'
                app.skills = ''
                app.skills_other = ''
                app.notes = ''
                app.feedback_message = ''
                app.anonymized_at = timezone.now()
                app.save(update_fields=[
                    'name', 'email', 'why_join', 'skills', 'skills_other',
                    'notes', 'feedback_message', 'anonymized_at'
                ])
                anonymized_count += 1

        self.stdout.write(self.style.SUCCESS(f"Successfully anonymized {anonymized_count} application(s) and purged related PII."))
