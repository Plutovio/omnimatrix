from django.contrib.sitemaps import Sitemap
from django.urls import reverse


class StaticPagesSitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return [
            'core:home',
            'projects:list',
            'ideas:list',
            'events:list',
            'memories:archive',
            'community:community',
            'community:skills',
            'applications:apply',
            'queries:index',
            'core:privacy',
            'core:terms',
        ]

    def location(self, item):
        return reverse(item)
