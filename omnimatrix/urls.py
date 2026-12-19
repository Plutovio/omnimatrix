from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.static import serve
from queries.sitemaps import StaticPagesSitemap

sitemaps = {
    'static': StaticPagesSitemap,
}

handler404 = 'core.views.handler404'
handler500 = 'core.views.handler500'
handler403 = 'core.views.handler403'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='django.contrib.sitemaps.views.sitemap'),
    path('assets/<path:path>', serve, {'document_root': settings.BASE_DIR / 'static' / 'assets'}),
    path('', include('core.urls')),
    path('projects/', include('projects.urls')),
    path('ideas/', include('ideas.urls')),
    path('events/', include('events.urls')),
    path('memories/', include('memories.urls')),
    path('community/', include('community.urls')),
    path('apply/', include('applications.urls')),
    path('queries/', include('queries.urls')),
    path('', include('accounts.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
