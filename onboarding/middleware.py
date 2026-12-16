import time

from django.contrib.auth import logout
from django.http import HttpResponse
from django.shortcuts import redirect, render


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


class ApplicantBodyLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if request.method != "POST" or request.resolver_match.url_name not in ("register", "register_temporary"):
            return None
        content_length = request.META.get("CONTENT_LENGTH") or "0"
        try:
            size = int(content_length)
        except (ValueError, TypeError):
            return HttpResponse("La solicitud no es válida.", status=400)
        if size < 0:
            return HttpResponse("La solicitud no es válida.", status=400)
        if size > 52 * 1024 * 1024:
            return render(request, "onboarding/attachment_limit.html", status=413)
        return None
