from django.shortcuts import redirect
from django.conf import settings
from django.utils import timezone
from datetime import timedelta


class ForcePasswordChangeMiddleware:
    """Redirect users with must_change_password=True to change-password page."""
    EXEMPT_URLS = [
        '/login/',
        '/logout/',
        '/change-password/',
        '/admin/',
        '/static/',
        '/media/',
    ]

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            path = request.path_info
            is_exempt = any(path.startswith(url) for url in self.EXEMPT_URLS)
            if not is_exempt:
                try:
                    if request.user.member_profile.must_change_password:
                        return redirect('accounts:change_password')
                except Exception:
                    pass
        return self.get_response(request)



