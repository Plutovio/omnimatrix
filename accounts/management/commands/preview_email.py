from django.core.management.base import BaseCommand
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from applications.models import Application
from core.models import SiteConfig


class Command(BaseCommand):
    help = 'Renders the HTML and text of an email template to the terminal using real or sample data.'

    def add_arguments(self, parser):
        parser.add_argument('template_name', type=str, help='Template name (e.g. application_accepted or emails/application_accepted.html)')
        parser.add_argument('--application', type=int, help='Application ID to load real data from')

    def handle(self, *args, **options):
        tpl_input = options['template_name']
        if not tpl_input.startswith('emails/'):
            tpl_base = f"emails/{tpl_input}"
        else:
            tpl_base = tpl_input

        if tpl_base.endswith('.html') or tpl_base.endswith('.txt'):
            html_tpl = tpl_base if tpl_base.endswith('.html') else tpl_base.replace('.txt', '.html')
            text_tpl = tpl_base if tpl_base.endswith('.txt') else tpl_base.replace('.html', '.txt')
        else:
            html_tpl = f"{tpl_base}.html"
            text_tpl = f"{tpl_base}.txt"

        app_id = options.get('application')
        application = None
        if app_id:
            application = Application.objects.filter(pk=app_id).first()
            if not application:
                self.stderr.write(f"Application ID {app_id} not found. Falling back to mock data.")

        if not application:
            application = Application(
                id=999,
                name="Aarav Sharma",
                email="aarav.sharma@example.com",
                year="2",
                branch="cse",
                why_join="Excited about AI robotics and fullstack web platforms.",
                skills="Python, Django, React, PyTorch",
                feedback_message="Strong technical fundamentals in algorithms.",
            )

        context = {
            'first_name': application.name.split()[0],
            'application': application,
            'site_url': getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008'),
            'booking_link': f"{getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008')}/apply/interview/book/sample-token/",
            'verification_link': f"{getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008')}/apply/verify-email/sample-token/",
            'whatsapp_group_url': 'https://chat.whatsapp.com/OmnimatrixCohort2027',
            'discord_invite_url': 'https://discord.gg/omnimatrix',
            'orientation_date': 'Saturday, Nov 28 • 5:00 PM IST',
            'contact_email': 'recruitment@omnimatrix.club',
            'assigned_division_name': 'Software & AI Systems',
            'update_by_date': 'Friday, Dec 5, 2026',
        }

        self.stdout.write(self.style.SUCCESS(f"=== PREVIEWING EMAIL: {html_tpl} ==="))
        try:
            rendered_html = render_to_string(html_tpl, context)
            self.stdout.write(self.style.MIGRATE_HEADING("--- HTML OUTPUT ---"))
            self.stdout.write(rendered_html)
        except Exception as e:
            self.stderr.write(f"Could not render HTML template {html_tpl}: {e}")

        try:
            rendered_text = render_to_string(text_tpl, context)
            self.stdout.write(self.style.MIGRATE_HEADING("--- PLAIN TEXT OUTPUT ---"))
            self.stdout.write(rendered_text)
        except Exception:
            self.stdout.write(self.style.MIGRATE_HEADING("--- STRIPPED PLAIN TEXT (NO DEDICATED TXT TPL) ---"))
            self.stdout.write(strip_tags(rendered_html))
