import datetime
from decimal import Decimal
import logging
from django.apps import apps
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import models, transaction, IntegrityError
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

logger = logging.getLogger(__name__)

NON_ESSENTIAL_TYPES = {
    'event_announcement',
    'event_reminder',
    'newsletter',
    'community_update',
    'idea_announcement',
}


class ModelNotFoundError(Exception):
    """Raised when a referenced model pk is not found during context deserialization."""
    pass


def serialize_context(value):
    """
    Recursively serialize context for storing in EmailOutbox JSONField.
    Converts Django model instances into {"__model__": "app_label.ModelName", "pk": obj.pk},
    and datetimes, dates, Decimals into tagged primitives.
    """
    if isinstance(value, models.Model):
        return {
            '__model__': f"{value._meta.app_label}.{value._meta.model_name}",
            'pk': value.pk,
        }
    if isinstance(value, datetime.datetime):
        return {
            '__type__': 'datetime',
            'val': value.isoformat(),
        }
    if isinstance(value, datetime.date):
        return {
            '__type__': 'date',
            'val': value.isoformat(),
        }
    if isinstance(value, Decimal):
        return {
            '__type__': 'decimal',
            'val': str(value),
        }
    if isinstance(value, dict):
        return {k: serialize_context(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [serialize_context(v) for v in value]
    return value


def deserialize_context(value):
    """
    Recursively deserialize context stored in EmailOutbox JSONField.
    Re-hydrates Django model instances and tagged primitives.
    Raises ModelNotFoundError if a model instance no longer exists in the DB.
    """
    if isinstance(value, dict):
        if '__model__' in value and 'pk' in value:
            app_label, model_name = value['__model__'].split('.')
            model_cls = apps.get_model(app_label, model_name)
            try:
                return model_cls.objects.get(pk=value['pk'])
            except model_cls.DoesNotExist:
                raise ModelNotFoundError(f"Referenced model {value['__model__']} with pk={value['pk']} no longer exists.")
        if '__type__' in value and 'val' in value:
            t = value['__type__']
            if t == 'datetime':
                return datetime.datetime.fromisoformat(value['val'])
            if t == 'date':
                return datetime.date.fromisoformat(value['val'])
            if t == 'decimal':
                return Decimal(value['val'])
        return {k: deserialize_context(v) for k, v in value.items()}
    if isinstance(value, list):
        return [deserialize_context(v) for v in value]
    return value


def serialize_attachments(attachments):
    """
    Serializes attachments for storage in outbox JSONField.
    Supports tuples (name, content, mimetype) and dict references.
    """
    if not attachments:
        return []
    result = []
    for att in attachments:
        if isinstance(att, dict):
            result.append(att)
        elif isinstance(att, (tuple, list)) and len(att) >= 2:
            name = att[0]
            content = att[1]
            mimetype = att[2] if len(att) > 2 else 'application/octet-stream'
            if isinstance(content, bytes):
                # decode as utf-8 or keep string
                try:
                    content = content.decode('utf-8')
                except Exception:
                    import base64
                    content = base64.b64encode(content).decode('ascii')
            result.append({'name': name, 'content': content, 'mimetype': mimetype})
    return result


def deliver_outbox_email(outbox):
    """
    Renders and sends a single EmailOutbox row.
    Records success or failure, handles retries and backoff.
    Returns True if sent, False otherwise.
    """
    from accounts.models import EmailLog, EmailSuppression, EmailOutbox
    from core.models import SiteConfig

    # Ensure fresh outbox instance
    if isinstance(outbox, (int, str)):
        try:
            outbox = EmailOutbox.objects.get(pk=outbox)
        except EmailOutbox.DoesNotExist:
            return False

    if outbox.status in ('sent', 'cancelled'):
        return False

    applicant_prefixes = ('application_', 'interview_', 'reviewer_alert', 'status_change', 'slot_', 'invite')
    if getattr(settings, 'APPLICANT_EMAILS_ENABLED', True) is False and any(outbox.email_type.startswith(p) for p in applicant_prefixes):
        outbox.status = 'cancelled'
        outbox.last_error = 'Applicant emails disabled via APPLICANT_EMAILS_ENABLED'
        outbox.save(update_fields=['status', 'last_error'])
        logger.info(f"Outbox #{outbox.id} cancelled: APPLICANT_EMAILS_ENABLED is False")
        return False

    # Check suppression for non-essential emails
    if outbox.email_type in NON_ESSENTIAL_TYPES:
        if EmailSuppression.objects.filter(email__iexact=outbox.recipient).exists():
            outbox.status = 'cancelled'
            outbox.last_error = f'Recipient {outbox.recipient} is suppressed'
            outbox.save(update_fields=['status', 'last_error'])
            logger.info(f"Outbox #{outbox.id} cancelled: {outbox.recipient} is suppressed")
            return False

    # Re-hydrate context
    try:
        context = deserialize_context(outbox.context)
    except ModelNotFoundError as exc:
        outbox.status = 'cancelled'
        outbox.last_error = f"Referenced model instance was deleted before sending: {exc}"
        outbox.save(update_fields=['status', 'last_error'])
        logger.warning(f"Outbox #{outbox.id} cancelled: {exc}")
        return False
    except Exception as exc:
        outbox.status = 'failed'
        outbox.last_error = f"Failed to deserialize context: {exc}"
        outbox.save(update_fields=['status', 'last_error'])
        logger.exception(f"Outbox #{outbox.id} context deserialization error: {exc}")
        return False

    # Render contents
    base_context = {
        'site_url': getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008'),
        'club_name': 'Omnimatrix',
        'tagline': "Build What's Next",
    }
    base_context.update(context or {})

    try:
        html_content = render_to_string(outbox.html_template, base_context)
        if outbox.text_template:
            text_content = render_to_string(outbox.text_template, base_context)
        else:
            text_content = strip_tags(html_content)
    except Exception as exc:
        outbox.status = 'failed'
        outbox.last_error = f"Template rendering failed: {exc}"
        outbox.save(update_fields=['status', 'last_error'])
        logger.exception(f"Template rendering failed for Outbox #{outbox.id}: {exc}")
        return False

    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', 'Omnimatrix <noreply@omnimatrix.club>')
    reply_to = getattr(settings, 'EMAIL_REPLY_TO', None)
    if not reply_to:
        try:
            cfg = SiteConfig.get_solo()
            reply_to = cfg.email or cfg.onboarding_contact_email or from_email
        except Exception:
            reply_to = from_email

    headers = {'Reply-To': reply_to}
    if outbox.email_type in NON_ESSENTIAL_TYPES:
        from django.core.signing import TimestampSigner
        signer = TimestampSigner()
        token = signer.sign(outbox.recipient)
        site_url = getattr(settings, 'SITE_URL', 'http://127.0.0.1:8008').rstrip('/')
        unsub_url = f"{site_url}/email/unsubscribe/{token}/"
        headers['List-Unsubscribe'] = f"<{unsub_url}>"
        headers['List-Unsubscribe-Post'] = 'List-Unsubscribe=One-Click'

    msg = EmailMultiAlternatives(
        subject=outbox.subject,
        body=text_content,
        from_email=from_email,
        to=[outbox.recipient],
        reply_to=[reply_to],
        headers=headers,
    )
    msg.attach_alternative(html_content, "text/html")

    # Handle attachments
    if outbox.attachments:
        for att in outbox.attachments:
            if isinstance(att, dict):
                if att.get('type') == 'ics' and att.get('slot_id'):
                    from applications.models import InterviewSlot
                    from applications.views import _generate_ics_content
                    try:
                        slot = InterviewSlot.objects.get(pk=att['slot_id'])
                        ics_data = _generate_ics_content(slot)
                        msg.attach(att.get('name', 'interview.ics'), ics_data, 'text/calendar')
                    except InterviewSlot.DoesNotExist:
                        logger.warning(f"Slot {att.get('slot_id')} missing for attachment in Outbox #{outbox.id}")
                elif 'name' in att and 'content' in att:
                    msg.attach(att['name'], att['content'], att.get('mimetype', 'application/octet-stream'))
            elif isinstance(att, (list, tuple)) and len(att) >= 2:
                msg.attach(*att)

    # Attempt sending
    try:
        msg.send(fail_silently=False)
        provider_msg_id = getattr(msg, 'extra_headers', {}).get('message-id', '')

        outbox.status = 'sent'
        outbox.sent_at = timezone.now()
        outbox.last_error = ''
        outbox.save(update_fields=['status', 'sent_at', 'last_error'])

        try:
            with transaction.atomic():
                log_obj = EmailLog.objects.filter(outbox=outbox).first() or EmailLog.objects.filter(dedup_key=outbox.dedup_key).first()
                if log_obj:
                    log_obj.status = 'sent'
                    log_obj.error_message = ''
                    log_obj.provider_message_id = provider_msg_id
                    log_obj.save(update_fields=['status', 'error_message', 'provider_message_id'])
                else:
                    EmailLog.objects.create(
                        outbox=outbox,
                        recipient=outbox.recipient,
                        subject=outbox.subject,
                        email_type=outbox.email_type,
                        dedup_key=outbox.dedup_key,
                        status='sent',
                        application=outbox.application,
                        provider_message_id=provider_msg_id,
                    )
        except IntegrityError:
            logger.info(f"Duplicate EmailLog prevented for Outbox #{outbox.id} with dedup_key={outbox.dedup_key}")
        except Exception as log_err:
            logger.warning(f"Could not write EmailLog for Outbox #{outbox.id}: {log_err}")

        logger.info(f"Successfully sent Outbox #{outbox.id} ({outbox.email_type}) to {outbox.recipient}")
        return True

    except Exception as send_exc:
        logger.exception(f"Error sending Outbox #{outbox.id} to {outbox.recipient}: {send_exc}")
        outbox.attempts += 1
        outbox.last_error = str(send_exc)

        backoff_minutes = [1, 5, 30]
        if outbox.attempts >= outbox.max_attempts:
            outbox.status = 'failed'
        else:
            delay = backoff_minutes[min(outbox.attempts - 1, len(backoff_minutes) - 1)]
            outbox.status = 'pending'
            outbox.send_after = timezone.now() + datetime.timedelta(minutes=delay)

        outbox.save(update_fields=['status', 'attempts', 'last_error', 'send_after'])

        try:
            with transaction.atomic():
                EmailLog.objects.create(
                    outbox=outbox,
                    recipient=outbox.recipient,
                    subject=outbox.subject,
                    email_type=outbox.email_type,
                    dedup_key=outbox.dedup_key,
                    status='failed',
                    error_message=str(send_exc),
                    application=outbox.application,
                )
        except IntegrityError:
            pass
        except Exception as log_err:
            logger.warning(f"Could not write failed EmailLog for Outbox #{outbox.id}: {log_err}")

        return False


def send_templated_email(recipient, subject, html_template, text_template=None, context=None,
                         email_type='generic', dedup_key=None, async_send=True,
                         attachments=None, application=None):
    """
    Enqueues a branded HTML + plain text email into EmailOutbox.
    If EMAIL_SEND_IMMEDIATELY is True (or async_send is False), delivers immediately in-process.
    Deduplication key prevents duplicate queueing and sends.
    """
    from accounts.models import EmailLog, EmailOutbox, EmailSuppression

    if not recipient:
        logger.warning(f"send_templated_email called with blank recipient for {email_type}")
        return 'skipped_no_email'

    # Check suppression for non-essential email
    if email_type in NON_ESSENTIAL_TYPES:
        if EmailSuppression.objects.filter(email__iexact=recipient).exists():
            logger.info(f"Skipping suppressed email for {recipient} ({email_type})")
            return 'skipped_unsubscribed'

    # Check dedup
    if dedup_key:
        if EmailLog.objects.filter(dedup_key=dedup_key, status='sent').exists() or EmailOutbox.objects.filter(dedup_key=dedup_key).exists():
            logger.info(f"Skipping duplicate email with dedup_key: {dedup_key}")
            return 'skipped_duplicate'

    applicant_prefixes = ('application_', 'interview_', 'reviewer_alert', 'status_change', 'slot_', 'invite')
    is_applicant_email = any(email_type.startswith(p) for p in applicant_prefixes)
    disabled = (getattr(settings, 'APPLICANT_EMAILS_ENABLED', True) is False and is_applicant_email)

    serialized_context = serialize_context(context or {})
    serialized_attachments = serialize_attachments(attachments)

    try:
        with transaction.atomic():
            outbox = EmailOutbox.objects.create(
                recipient=recipient,
                subject=subject,
                html_template=html_template,
                text_template=text_template,
                context=serialized_context,
                email_type=email_type,
                dedup_key=dedup_key,
                status='cancelled' if disabled else 'pending',
                last_error='Applicant emails disabled via APPLICANT_EMAILS_ENABLED' if disabled else '',
                max_attempts=getattr(settings, 'EMAIL_MAX_ATTEMPTS', 3),
                attachments=serialized_attachments,
                application=application,
            )
    except IntegrityError:
        logger.info(f"Duplicate outbox entry prevented by unique dedup_key: {dedup_key}")
        return 'skipped_duplicate'

    if disabled:
        return 'skipped_disabled'

    send_immediately = getattr(settings, 'EMAIL_SEND_IMMEDIATELY', True)
    if send_immediately or not async_send:
        try:
            deliver_outbox_email(outbox)
        except Exception as exc:
            logger.exception(f"Immediate outbox delivery exception for Outbox #{outbox.id}: {exc}")

    return 'queued'
