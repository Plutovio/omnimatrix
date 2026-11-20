from django.utils import timezone
from .models import SiteConfig
from projects.models import Project
from events.models import Event, sync_event_statuses


def global_context(request):
    config = SiteConfig.get_solo()
    sync_event_statuses()
    today = timezone.now().date()
    return {
        'site_config': config,
        'nav_upcoming_events': Event.objects.filter(status='upcoming', date__gte=today).count(),
    }
