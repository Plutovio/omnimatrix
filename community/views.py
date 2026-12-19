from django.shortcuts import render, get_object_or_404
from django.db.models import Q
from .models import AboutOmnimatrix, Division, TeamMember, CommunityUpdate, SkillTrack


def community(request):
    about = AboutOmnimatrix.get_solo()
    all_divisions = Division.objects.prefetch_related('members').order_by('order', 'name')
    division_cards = []
    for div in all_divisions:
        active_members = [m for m in div.members.all() if m.is_active]
        leads = [m for m in active_members if m.role in ('lead', 'founder')]
        members = [m for m in active_members if m.role not in ('lead', 'founder')]
        division_cards.append({
            'division': div,
            'leads': leads,
            'members': members,
            'total_count': len(active_members),
        })

    founders = TeamMember.objects.filter(role='founder', is_active=True)
    leads = TeamMember.objects.filter(role='lead', is_active=True)
    update_type = request.GET.get('type', '')
    updates = CommunityUpdate.objects.filter(is_active=True)
    if update_type:
        updates = updates.filter(update_type=update_type)
    context = {
        'about': about,
        'divisions': all_divisions,
        'division_cards': division_cards,
        'founders': founders,
        'leads': leads,
        'updates': updates,
        'update_types': CommunityUpdate.UPDATE_TYPES,
        'selected_type': update_type,
    }
    return render(request, 'community/community.html', context)


def update_detail(request, slug):
    update = get_object_or_404(CommunityUpdate, slug=slug, is_active=True)
    return render(request, 'community/update_detail.html', {'update': update})


def skill_tracks(request):
    tracks = list(SkillTrack.objects.prefetch_related('levels__resources').all())
    requested = request.GET.get('track', '').strip().lower()
    active_track_id = None
    if requested:
        for t in tracks:
            if (t.skill_key and t.skill_key.lower() == requested) or t.slug.lower() == requested:
                active_track_id = t.id
                break
    if active_track_id is None and tracks:
        active_track_id = tracks[0].id

    return render(request, 'community/skill_tracks.html', {
        'tracks': tracks,
        'active_track_id': active_track_id,
        'requested_track': requested,
    })
