import logging
from accounts.models import ActivityLog

logger = logging.getLogger(__name__)


def log_activity(user, action, obj=None, details=''):
    """
    Helper to record an ActivityLog entry for auditing user and system actions.
    """
    try:
        model_name = ''
        object_id = ''
        object_repr = ''

        if obj is not None:
            model_name = getattr(obj._meta, 'verbose_name', obj.__class__.__name__)
            object_id = str(getattr(obj, 'pk', ''))
            object_repr = str(obj)[:300]

        actual_user = user if (user and hasattr(user, 'is_authenticated') and user.is_authenticated) else None

        return ActivityLog.objects.create(
            user=actual_user,
            action=action,
            model_name=model_name,
            object_id=object_id,
            object_repr=object_repr,
            details=str(details),
        )
    except Exception as exc:
        logger.warning(f"Failed to record ActivityLog: {exc}")
        return None
