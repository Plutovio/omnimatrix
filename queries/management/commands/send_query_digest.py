from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone
from core.services import send_templated_email
from queries.models import Query


class Command(BaseCommand):
    help = 'Send a daily digest email for unanswered queries older than 48 hours.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--hours',
            type=int,
            default=48,
            help='Age threshold in hours for unanswered queries (default: 48).',
        )

    def handle(self, *args, **options):
        hours = options['hours']
        cutoff = timezone.now() - timedelta(hours=hours)
        overdue = list(
            Query.objects.filter(
                status__in=['new', 'in_progress'],
                created_at__lte=cutoff,
            ).order_by('created_at')
        )
        if not overdue:
            self.stdout.write(f'No unanswered queries older than {hours} hours.')
            return

        team_email = getattr(settings, 'QUERIES_NOTIFICATION_EMAIL', '') or getattr(settings, 'DEFAULT_FROM_EMAIL', '')
        if '<' in team_email and '>' in team_email:
            team_email = team_email.split('<', 1)[1].split('>', 1)[0].strip()

        if not team_email:
            self.stdout.write(self.style.WARNING('QUERIES_NOTIFICATION_EMAIL is not configured.'))
            return

        today_key = timezone.now().strftime('%Y-%m-%d')
        res = send_templated_email(
            recipient=team_email,
            subject=f'Daily Digest: {len(overdue)} Unanswered Query/Queries (>{hours}h)',
            html_template='emails/query_digest.html',
            text_template='emails/query_digest.txt',
            context={'queries': overdue, 'hours': hours, 'count': len(overdue)},
            email_type='query_digest',
            dedup_key=f'query_digest_{today_key}',
        )
        self.stdout.write(self.style.SUCCESS(f'Digest processed ({res}) for {len(overdue)} overdue query/queries to {team_email}.'))
