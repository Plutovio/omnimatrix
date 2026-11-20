from django.shortcuts import render
from django.utils import timezone
from django.http import JsonResponse
from django.db.models import Q
from .models import SiteConfig, SiteStat
from projects.models import Project
from events.models import Event, Competition
from memories.models import MediaItem, Album
from community.models import AboutOmnimatrix, SkillTrack
from ideas.models import Idea


def home(request):
    config = SiteConfig.get_solo()
    stats = SiteStat.objects.filter(is_active=True).order_by('order')
    featured_projects = Project.objects.filter(featured=True).select_related('category').prefetch_related('technologies')[:6]
    today = timezone.now().date()
    upcoming_competitions = Competition.objects.filter(status='upcoming').select_related('track', 'team_lead')[:4]

    # Dynamically select the highlight upcoming event from events page (must be upcoming and on or after today)
    highlight_event = Event.objects.filter(featured=True, status='upcoming', date__gte=today).order_by('date').first()
    if not highlight_event:
        highlight_event = Event.objects.filter(status='upcoming', date__gte=today).order_by('date').first()

    context = {
        'config': config,
        'stats': stats,
        'featured_projects': featured_projects,
        'highlight_event': highlight_event,
        'upcoming_competitions': upcoming_competitions,
    }
    return render(request, 'core/home.html', context)


def site_search(request):
    """
    Site-wide search page.
    Queries only public models: Project, Idea, Event, Competition, Album.
    Never returns private data (Application, EventRegistration, IdeaSubmission, EmailLog, LoginAttempt).
    """
    query = request.GET.get('q', '').strip()
    results = {
        'projects': [],
        'ideas': [],
        'events': [],
        'competitions': [],
        'albums': [],
    }
    total_count = 0

    if query:
        # Search Projects
        results['projects'] = list(Project.objects.filter(
            Q(name__icontains=query) |
            Q(short_description__icontains=query) |
            Q(full_description__icontains=query) |
            Q(problem_solved__icontains=query) |
            Q(team_members__icontains=query)
        ).distinct()[:10])

        # Search Ideas
        results['ideas'] = list(Idea.objects.filter(
            is_active=True
        ).filter(
            Q(title__icontains=query) |
            Q(short_description__icontains=query) |
            Q(full_description__icontains=query) |
            Q(tags__icontains=query)
        ).distinct()[:10])

        # Search Events
        results['events'] = list(Event.objects.filter(
            Q(name__icontains=query) |
            Q(description__icontains=query) |
            Q(location__icontains=query) |
            Q(organizers__icontains=query)
        ).distinct()[:10])

        # Search Competitions
        results['competitions'] = list(Competition.objects.filter(
            Q(title__icontains=query) |
            Q(theme__icontains=query) |
            Q(short_description__icontains=query)
        ).distinct()[:10])

        # Search Memories Albums
        results['albums'] = list(Album.objects.filter(
            Q(title__icontains=query) |
            Q(description__icontains=query)
        ).distinct()[:10])

        total_count = sum(len(v) for v in results.values())

    context = {
        'query': query,
        'results': results,
        'total_count': total_count,
    }
    return render(request, 'core/search.html', context)


def search_suggestions(request):
    """JSON API for Ctrl+K live suggestion dropdown."""
    query = request.GET.get('q', '').strip()
    if not query or len(query) < 2:
        return JsonResponse({'suggestions': []})

    suggestions = []

    # Projects
    for p in Project.objects.filter(Q(name__icontains=query) | Q(short_description__icontains=query))[:4]:
        suggestions.append({
            'title': p.name,
            'category': 'Project',
            'url': f'/projects/{p.slug}/',
            'snippet': p.short_description[:80],
        })

    # Ideas
    for i in Idea.objects.filter(is_active=True).filter(Q(title__icontains=query) | Q(short_description__icontains=query))[:3]:
        suggestions.append({
            'title': i.title,
            'category': 'Idea / Roadmap',
            'url': f'/ideas/{i.slug}/',
            'snippet': i.short_description[:80],
        })

    # Events
    for e in Event.objects.filter(Q(name__icontains=query) | Q(location__icontains=query))[:3]:
        suggestions.append({
            'title': e.name,
            'category': 'Event',
            'url': f'/events/{e.slug}/',
            'snippet': f"{e.date.strftime('%b %d, %Y')} • {e.location}",
        })

    # Competitions
    for c in Competition.objects.filter(Q(title__icontains=query) | Q(theme__icontains=query))[:3]:
        suggestions.append({
            'title': c.title,
            'category': 'Competition',
            'url': f'/events/competitions/{c.slug}/',
            'snippet': f"Theme: {c.theme} ({c.get_level_display()})",
        })

    return JsonResponse({'suggestions': suggestions})


def handler404(request, exception):
    return render(request, '404.html', status=404)


def handler500(request):
    return render(request, '500.html', status=500)


def handler403(request, exception):
    return render(request, '403.html', status=403)

