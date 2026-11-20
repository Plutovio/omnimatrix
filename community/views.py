from django.shortcuts import render, get_object_or_404
from .models import AboutOmnimatrix, Division, TeamMember, CommunityUpdate, SkillTrack, SkillLevel


def community(request):
    about = AboutOmnimatrix.get_solo()
    divisions = Division.objects.prefetch_related('members').filter(members__is_active=True).distinct()
    # Also get founders/leads without division grouping first
    founders = TeamMember.objects.filter(role='founder', is_active=True)
    leads = TeamMember.objects.filter(role='lead', is_active=True)
    update_type = request.GET.get('type', '')
    updates = CommunityUpdate.objects.filter(is_active=True)
    if update_type:
        updates = updates.filter(update_type=update_type)
    context = {
        'about': about,
        'divisions': divisions,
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
    tracks = SkillTrack.objects.prefetch_related('levels').all()
    return render(request, 'community/skill_tracks.html', {'tracks': tracks})

