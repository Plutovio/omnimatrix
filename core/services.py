import logging
import threading
import time
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags

logger = logging.getLogger(__name__)


def _send_email_task(recipient, subject, html_template, text_template, context, email_type,
                     dedup_key=None, attachments=None, application=None):
    from accounts.models import EmailLog
    from django.db import transaction, IntegrityError

    # Setting to disable applicant/interview emails during staging or testing
    applicant_prefixes = ('application_', 'interview_', 'reviewer_alert', 'status_change', 'slot_', 'invite')
    if getattr(settings, 'APPLICANT_EMAILS_ENABLED', True) is False and any(email_type.startswith(p) for p in applicant_prefixes):
        logger.info(f"Applicant emails disabled via APPLICANT_EMAILS_ENABLED. Skipping {email_type} to {recipient}")
        return False

    # Check deduplication atomically
    if dedup_key:
        if EmailLog.objects.filter(dedup_key=dedup_key, status='sent').exists():
            logger.info(f"Skipping duplicate email with dedup_key: {dedup_key}")
            return False

    # Render contents
    base_context = {
        'site_url': getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008'),
        'club_name': 'Omnimatrix',
        'tagline': "Build What's Next",
    }
    base_context.update(context or {})

    html_content = render_to_string(html_template, base_context)
    if text_template:
        text_content = render_to_string(text_template, base_context)
    else:
        text_content = strip_tags(html_content)

    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'Omnimatrix <noreply@omnimatrix.club>')

    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_content,
        from_email=from_email,
        to=[recipient],
    )
    msg.attach_alternative(html_content, "text/html")

    if attachments:
        for att in attachments:
            if isinstance(att, tuple) and len(att) >= 2:
                msg.attach(*att)

    # Attempt sending with one automatic retry on failure
    send_success = False
    send_error = None

    try:
        msg.send(fail_silently=False)
        send_success = True
    except Exception as first_exc:
        logger.warning(f"Initial send attempt failed for {recipient} ({email_type}): {first_exc}. Retrying once...")
        try:
            time.sleep(0.5)
            msg.send(fail_silently=False)
            send_success = True
        except Exception as retry_exc:
            send_error = retry_exc
            logger.exception(f"Failed retry sending {email_type} email to {recipient}: {retry_exc}")

    if send_success:
        try:
            with transaction.atomic():
                EmailLog.objects.create(
                    recipient=recipient,
                    subject=subject,
                    email_type=email_type,
                    dedup_key=dedup_key,
                    status='sent',
                    application=application,
                )
        except IntegrityError:
            logger.info(f"Duplicate email log prevented by unique dedup_key: {dedup_key}")
        except Exception as log_err:
            logger.warning(f"Could not write EmailLog: {log_err}")
        logger.info(f"Sent {email_type} email to {recipient}")
        return True
    else:
        try:
            with transaction.atomic():
                EmailLog.objects.create(
                    recipient=recipient,
                    subject=subject,
                    email_type=email_type,
                    dedup_key=dedup_key,
                    status='failed',
                    error_message=str(send_error),
                    application=application,
                )
        except IntegrityError:
            pass
        except Exception as log_err:
            logger.warning(f"Could not write failed EmailLog: {log_err}")
        return False


def send_templated_email(recipient, subject, html_template, text_template=None, context=None,
                         email_type='generic', dedup_key=None, async_send=True,
                         attachments=None, application=None):
    """
    Sends a branded HTML + plain text email asynchronously using a thread.
    Deduplication key prevents duplicate sends.
    In testing environments (manage.py test), sends synchronously to prevent SQLite lock contention.
    """
    import sys
    if 'test' in sys.argv:
        async_send = False

    if context is None:
        context = {}

    if async_send:
        t = threading.Thread(
            target=_send_email_task,
            args=(recipient, subject, html_template, text_template, context, email_type,
                  dedup_key, attachments, application),
            daemon=True
        )
        t.start()
        return True
    else:
        return _send_email_task(
            recipient, subject, html_template, text_template, context, email_type,
            dedup_key, attachments, application
        )
