from django.conf import settings
from django.core.cache import cache
from django.utils.text import slugify


def get_client_ip(request):
    """
    Extract the real client IP address safely behind trusted reverse proxies.
    Never trusts the leftmost X-Forwarded-For entry (which clients can spoof).
    When TRUSTED_PROXY_COUNT > 0 (e.g. 1 on Render), selects the entry appended
    by the rightmost trusted proxy hop: parts[-TRUSTED_PROXY_COUNT].
    When TRUSTED_PROXY_COUNT == 0 (default in DEBUG), uses REMOTE_ADDR only.
    """
    trusted_proxies = getattr(settings, 'TRUSTED_PROXY_COUNT', 0 if settings.DEBUG else 1)
    if trusted_proxies and trusted_proxies > 0:
        forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if forwarded:
            parts = [p.strip() for p in forwarded.split(',') if p.strip()]
            if parts:
                idx = max(0, len(parts) - trusted_proxies)
                return parts[idx]
    return request.META.get('REMOTE_ADDR', '0.0.0.0')


def is_rate_limited(request, scope, limit=5, window_seconds=600):
    """
    Simple cache-backed IP rate limiter for public form submissions.
    Returns True if the caller has exceeded `limit` requests within `window_seconds`.
    """
    ip = get_client_ip(request)
    cache_key = f'ratelimit:{scope}:{ip}'
    count = cache.get(cache_key, 0)
    if count >= limit:
        return True
    if count == 0:
        cache.set(cache_key, 1, timeout=window_seconds)
    else:
        try:
            cache.incr(cache_key)
        except ValueError:
            cache.set(cache_key, count + 1, timeout=window_seconds)
    return False


def get_unique_slug(model_instance_or_cls, text, instance_id=None, reserved_slugs=None):
    """
    Generate a unique slug for a given model class or model instance based on text.
    Handles duplicate prevention and reserved slug collisions.
    """
    if hasattr(model_instance_or_cls, '_meta'):
        # It's an instance or model class
        if isinstance(model_instance_or_cls, type):
            model_cls = model_instance_or_cls
        else:
            model_cls = model_instance_or_cls.__class__
            if instance_id is None and getattr(model_instance_or_cls, 'pk', None):
                instance_id = model_instance_or_cls.pk
    else:
        model_cls = model_instance_or_cls

    reserved = set(reserved_slugs or [])
    base = slugify(text) or 'item'
    slug = base
    counter = 1
    qs = model_cls.objects.all()
    if instance_id:
        qs = qs.exclude(id=instance_id)

    while slug in reserved or qs.filter(slug=slug).exists():
        slug = f"{base}-{counter}"
        counter += 1
    return slug
