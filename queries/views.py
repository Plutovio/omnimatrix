from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.shortcuts import redirect, render
from core.services import send_templated_email
from core.utils import is_rate_limited
from .forms import QueryForm
from .models import FAQ, Query


def _email_rate_limit_key(email):
    return f'ratelimit:query_email:{email.lower().strip()}'


def _is_email_rate_limited(email, limit=5):
    if not email:
        return False
    return cache.get(_email_rate_limit_key(email), 0) >= limit


def _increment_email_rate_limit(email, window_seconds=3600):
    if not email:
        return
    key = _email_rate_limit_key(email)
    count = cache.get(key, 0)
    if count == 0:
        cache.set(key, 1, timeout=window_seconds)
    else:
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, count + 1, timeout=window_seconds)


def _build_page_context(form, request):
    faq_q = request.GET.get('faq_q', '').strip()
    faq_category = request.GET.get('faq_category', '').strip()

    faqs = FAQ.objects.filter(is_published=True)
    if faq_category:
        faqs = faqs.filter(category=faq_category)
    if faq_q:
        faqs = faqs.filter(Q(question__icontains=faq_q) | Q(answer__icontains=faq_q))

    # Strict privacy: require BOTH asker opt-in AND team publish approval
    answered_queries = Query.objects.filter(
        status='answered',
        is_public_requested=True,
        is_public_published=True,
    ).exclude(public_answer='').order_by('-answered_at', '-created_at')[:12]

    return {
        'form': form,
        'category_choices': Query.CATEGORY_CHOICES,
        'year_choices': form.fields['year'].choices,
        'branch_choices': form.fields['branch'].choices,
        'max_message_length': Query.MAX_MESSAGE_LENGTH,
        'faqs': faqs,
        'faq_q': faq_q,
        'faq_category': faq_category,
        'answered_queries': answered_queries,
    }


def queries_page(request):
    if request.method == 'POST':
        # Honeypot: silently discard bot submissions
        if request.POST.get('website'):
            request.session['query_reference_id'] = 'QRY-0000'
            request.session['query_email'] = ''
            return redirect('queries:success')

        ip_limited = is_rate_limited(request, scope='query_submit', limit=5, window_seconds=600)
        if ip_limited:
            form = QueryForm(request.POST)
            ctx = _build_page_context(form, request)
            ctx['error'] = 'Too many queries submitted from your network recently. Please wait a few minutes and try again.'
            return render(request, 'queries/index.html', ctx, status=429)

        form = QueryForm(request.POST)
        if form.is_valid():
            email_val = form.cleaned_data['email']
            # Check per-email limit BEFORE saving; only increment AFTER valid submission
            if _is_email_rate_limited(email_val, limit=5):
                ctx = _build_page_context(form, request)
                ctx['error'] = 'Too many queries submitted from this email address recently. Please wait and try again.'
                return render(request, 'queries/index.html', ctx, status=429)

            query = form.save()
            _increment_email_rate_limit(email_val, window_seconds=3600)

            # 1. Send acknowledgement email to the asker
            send_templated_email(
                recipient=query.email,
                subject=f'Query Received [{query.reference_id}]: {query.subject} - Omnimatrix',
                html_template='emails/query_acknowledgement.html',
                text_template='emails/query_acknowledgement.txt',
                context={'query': query},
                email_type='query_ack',
                dedup_key=f'query_ack_{query.id}',
            )

            # 2. Notify the team via configurable email setting
            team_email = getattr(settings, 'QUERIES_NOTIFICATION_EMAIL', '') or getattr(settings, 'DEFAULT_FROM_EMAIL', '')
            if team_email:
                if '<' in team_email and '>' in team_email:
                    team_email = team_email.split('<', 1)[1].split('>', 1)[0].strip()
                send_templated_email(
                    recipient=team_email,
                    subject=f'New Query [{query.reference_id}]: {query.subject}',
                    html_template='emails/query_team_notification.html',
                    text_template='emails/query_team_notification.txt',
                    context={'query': query},
                    email_type='query_team_alert',
                    dedup_key=f'query_team_alert_{query.id}',
                )

            request.session['query_reference_id'] = query.reference_id
            request.session['query_email'] = query.email
            return redirect('queries:success')
    else:
        form = QueryForm()

    return render(request, 'queries/index.html', _build_page_context(form, request))


def query_success(request):
    ref_id = request.session.pop('query_reference_id', None)
    email = request.session.pop('query_email', None)
    return render(request, 'queries/success.html', {
        'reference_id': ref_id,
        'email': email,
    })
