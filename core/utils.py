from django.utils.text import slugify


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
