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
    # Pull upcoming competitions directly from the Events model
    upcoming_competitions = list(
        Event.objects.filter(
            Q(status='upcoming') | Q(date__gte=today)
        ).filter(
            Q(event_type__name__icontains='competition') |
            Q(event_type__name__icontains='hackathon') |
            Q(event_type__name__icontains='tournament')
        ).select_related('event_type').order_by('date')[:4]
    )
    if not upcoming_competitions:
        upcoming_competitions = list(
            Event.objects.filter(Q(status='upcoming') | Q(date__gte=today))
            .select_related('event_type')
            .order_by('date')[:4]
        )

    # Dynamically select the highlight upcoming event from events page (must be upcoming and on or after today)
    highlight_event = Event.objects.filter(featured=True, status='upcoming', date__gte=today).order_by('date').first()
    if not highlight_event:
        highlight_event = Event.objects.filter(status='upcoming', date__gte=today).order_by('date').first()

    # Check if there is a featured video story for the hero button
    story_video = MediaItem.objects.filter(media_type='video', featured=True).select_related('album').first()

    context = {
        'config': config,
        'stats': stats,
        'featured_projects': featured_projects,
        'highlight_event': highlight_event,
        'upcoming_competitions': upcoming_competitions,
        'story_video': story_video,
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

    # Memories (Albums)
    for a in Album.objects.filter(Q(title__icontains=query) | Q(description__icontains=query))[:3]:
        suggestions.append({
            'title': a.title,
            'category': 'Memory',
            'url': f'/memories/{a.slug}/',
            'snippet': f"{a.year} • {a.get_category_display()}",
        })

    # Queries & FAQs (public only — never private emails/notes)
    from queries.models import FAQ as QueryFAQ, Query as ClubQuery
    for faq in QueryFAQ.objects.filter(is_published=True).filter(
        Q(question__icontains=query) | Q(answer__icontains=query)
    )[:3]:
        suggestions.append({
            'title': faq.question,
            'category': 'Queries / FAQ',
            'url': f'/queries/?faq_q={query}#faq',
            'snippet': faq.get_category_display(),
        })
    for q_obj in ClubQuery.objects.filter(status='answered', is_public_published=True).filter(
        Q(subject__icontains=query) | Q(public_answer__icontains=query)
    )[:2]:
        suggestions.append({
            'title': q_obj.subject,
            'category': 'Queries / Answered',
            'url': '/queries/#answered',
            'snippet': f"Asked by {q_obj.first_name}",
        })

    return JsonResponse({'suggestions': suggestions})


def privacy_policy(request):
    config = SiteConfig.get_solo()
    return render(request, 'core/privacy.html', {
        'config': config,
        'retention_days': getattr(__import__('django.conf').conf.settings, 'APPLICATION_RETENTION_DAYS', 365),
        'contact_email': config.email or 'contact@omnimatrix.club',
    })


def terms_of_use(request):
    config = SiteConfig.get_solo()
    return render(request, 'core/terms.html', {
        'config': config,
        'contact_email': config.email or 'contact@omnimatrix.club',
    })


def robots_txt(request):
    from django.http import HttpResponse
    sitemap_url = request.build_absolute_uri('/sitemap.xml')
    lines = [
        'User-agent: *',
        'Allow: /',
        'Disallow: /admin/',
        'Disallow: /admin-portal/',
        'Disallow: /dashboard/',
        'Disallow: /api/',
        f'Sitemap: {sitemap_url}',
    ]
    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain; charset=utf-8')


def health_check(request):
    from django.db import connection
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        return JsonResponse({'status': 'ok'}, status=200)
    except Exception:
        return JsonResponse({'status': 'error', 'detail': 'database unavailable'}, status=503)


def handler404(request, exception):
    return render(request, '404.html', status=404)


def handler500(request):
    return render(request, '500.html', status=500)


def handler403(request, exception):
    return render(request, '403.html', status=403)

