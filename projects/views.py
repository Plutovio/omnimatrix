from django.shortcuts import render, get_object_or_404
from django.core.paginator import Paginator
from django.db.models import Q
from .models import Project, ProjectCategory


def project_list(request):
    projects_qs = Project.objects.select_related('category').prefetch_related('technologies')
    categories = ProjectCategory.objects.all()
    category_slug = request.GET.get('category', '')
    search = request.GET.get('q', '')
    status = request.GET.get('status', '')

    if category_slug:
        projects_qs = projects_qs.filter(category__slug=category_slug)
    if search:
        projects_qs = projects_qs.filter(Q(name__icontains=search) | Q(short_description__icontains=search))
    if status:
        projects_qs = projects_qs.filter(status=status)

    paginator = Paginator(projects_qs, 8)
    page_obj = paginator.get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)

    context = {
        'projects': page_obj,
        'page_obj': page_obj,
        'query_string': params.urlencode(),
        'categories': categories,
        'selected_category': category_slug,
        'search': search,
        'status': status,
        'status_choices': Project.STATUS_CHOICES,
    }
    return render(request, 'projects/list.html', context)


def project_detail(request, slug):
    project = get_object_or_404(Project, slug=slug)
    return render(request, 'projects/detail.html', {'project': project})
