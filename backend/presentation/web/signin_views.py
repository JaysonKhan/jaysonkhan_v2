"""Signing in to the site itself: one page with both ways in, Google One Tap, and signing out.

A visitor is either a Telegram visitor or a Google account (`interactions.identity`); the Google
account is the same one LiveBridge uses (`livebridge.Account`). The Google redirect flow lives in
`account_views` (google_start / google_callback); this module adds the page that offers it next to
the Telegram widget, the endpoint Google One Tap posts its ID token to, and a sign-out that clears
both identities. Tokens and e-mail addresses are never logged.
"""
import json

from apptelemetry import ratelimit
from django.conf import settings
from django.http import HttpResponseNotAllowed, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from interactions.identity import TG_SESSION_KEY, current_actor, forget_actor
from interactions.views import _is_same_origin
from livebridge import google
from livebridge.session import sign_in, sign_out

from .account_views import GOOGLE_FAILURES


def _next_url(request, value: str | None) -> str:
    """A same-site path to go back to; the home page when there is none."""
    if value and value.startswith('/') and url_has_allowed_host_and_scheme(
            value, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return value
    return reverse('home')


def sign_in_page(request):
    if request.method != 'GET':
        return HttpResponseNotAllowed(['GET'])
    next_url = _next_url(request, request.GET.get('next'))
    if current_actor(request):
        return redirect(next_url)
    return render(request, 'web/signin.html', {
        'next_url': next_url,
        'google_ready': bool(settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET),
    })


@require_POST
def site_sign_out(request):
    """Signs the visitor out of both identities; staff login and the rest of the session stay."""
    request.session.pop(TG_SESSION_KEY, None)
    sign_out(request)
    forget_actor(request)
    return redirect(_next_url(request, request.POST.get('next')))


@csrf_exempt  # no CSRF token on a guest's page; the Origin check below is what stops cross-site posts
@require_POST
def google_one_tap(request):
    """Google One Tap hands the page an ID token; the page posts it here and gets signed in."""
    if not _is_same_origin(request):
        return JsonResponse({'error': 'Forbidden'}, status=403)
    try:
        credential = json.loads(request.body).get('credential')
    except (ValueError, AttributeError):
        credential = None
    if not isinstance(credential, str) or not credential:
        return JsonResponse({'error': 'credential is required'}, status=400)

    address = ratelimit.address_hash(request)
    if ratelimit.exceeded(GOOGLE_FAILURES, address):
        return JsonResponse({'error': 'Too many failed sign-ins'}, status=429)
    info = google.verify_id_token(credential)
    if info is None:
        ratelimit.hit(GOOGLE_FAILURES, address)
        return JsonResponse({'error': 'Google sign-in failed'}, status=401)
    account = google.account_for(info)
    if account is None:
        return JsonResponse({'error': 'This account is closed'}, status=403)
    sign_in(request, account)
    forget_actor(request)
    return JsonResponse({'status': 'ok'})
