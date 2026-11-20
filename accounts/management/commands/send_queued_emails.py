import time
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from accounts.models import EmailOutbox
from core.services import deliver_outbox_email

HEARTBEAT_FILE = Path(settings.BASE_DIR) / '.worker_heartbeat'


def touch_heartbeat():
    try:
        HEARTBEAT_FILE.write_text(timezone.now().isoformat())
    except Exception:
        pass


class Command(BaseCommand):
    help = 'Processes pending emails in the EmailOutbox queue and sends them.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--loop',
            action='store_true',
            help='Run continuously in a loop at the specified interval.',
        )
        parser.add_argument(
            '--interval',
            type=int,
            default=30,
            help='Sleep interval in seconds when running with --loop (default: 30).',
        )
        parser.add_argument(
            '--batch-size',
            type=int,
            default=50,
            help='Maximum number of emails to claim per iteration (default: 50).',
        )

    def handle(self, *args, **options):
        loop = options['loop']
        interval = options['interval']
        batch_size = options['batch_size']

        self.stdout.write(self.style.SUCCESS(f"Starting send_queued_emails (loop={loop}, interval={interval}s)..."))

        try:
            while True:
                processed = self.process_batch(batch_size)
                touch_heartbeat()
                if not loop:
                    break
                time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("send_queued_emails stopped by user."))

    def process_batch(self, batch_size):
        now = timezone.now()
        # Find candidates
        candidate_ids = list(
            EmailOutbox.objects.filter(
                status='pending',
                send_after__lte=now,
            ).order_by('send_after', 'created_at').values_list('id', flat=True)[:batch_size]
        )

        if not candidate_ids:
            return 0

        processed = 0
        for outbox_id in candidate_ids:
            # Atomic conditional update claim
            claimed = EmailOutbox.objects.filter(
                id=outbox_id,
                status='pending',
            ).update(status='sending')

            if claimed == 1:
                try:
                    outbox = EmailOutbox.objects.get(pk=outbox_id)
                    deliver_outbox_email(outbox)
                    processed += 1
                except Exception as exc:
                    self.stderr.write(f"Error delivering outbox #{outbox_id}: {exc}")
                    # Revert to failed or pending
                    try:
                        EmailOutbox.objects.filter(id=outbox_id, status='sending').update(
                            status='failed',
                            last_error=f"Worker uncaught exception: {exc}"
                        )
                    except Exception:
                        pass

        if processed > 0:
            self.stdout.write(f"Processed {processed} queued email(s).")
        return processed
