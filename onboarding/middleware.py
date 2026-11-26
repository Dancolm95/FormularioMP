import time

from django.contrib.auth import logout
from django.shortcuts import redirect


class AdminSessionMiddleware:
    """Enforce both an absolute 12-hour limit and a 30-minute idle limit."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/rrhh/") and request.user.is_authenticated:
            now = int(time.time())
            login_at = request.session.get("hr_login_at", now)
            last_seen = request.session.get("hr_last_seen", now)
            if now - login_at >= 12 * 3600 or now - last_seen >= 30 * 60:
                logout(request)
                return redirect("rrhh_login")
            request.session["hr_login_at"] = login_at
            request.session["hr_last_seen"] = now
        return self.get_response(request)
