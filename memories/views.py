from django.shortcuts import render, get_object_or_404
from django.core.paginator import Paginator
from .models import Album, MediaItem


def archive(request):
    albums_qs = Album.objects.prefetch_related('media_items', 'sections')
    category = request.GET.get('category', '')
    year = request.GET.get('year', '')
    years = Album.objects.values_list('year', flat=True).distinct().order_by('-year')
    categories = Album.CATEGORY_CHOICES

    if category:
        albums_qs = albums_qs.filter(category=category)
    if year:
        albums_qs = albums_qs.filter(year=year)

    paginator = Paginator(albums_qs, 6)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)

    context = {
        'albums': page_obj,
        'page_obj': page_obj,
        'query_string': params.urlencode(),
        'years': years,
        'categories': categories,
        'selected_category': category,
        'selected_year': year,
    }
    return render(request, 'memories/archive.html', context)


def album_detail(request, slug):
    album = get_object_or_404(Album, slug=slug)
    sections = album.sections.prefetch_related('media_items')
    unsectioned = album.media_items.filter(section__isnull=True)
    return render(request, 'memories/album_detail.html', {
        'album': album,
        'sections': sections,
        'unsectioned': unsectioned,
    })
