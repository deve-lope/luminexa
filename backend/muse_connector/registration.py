"""Dynamic client registration (RFC 7591) limited to Meta Muse.

Muse registers a fresh public client every time a provider connects, so providers never
handle a client ID. Registration is open to anyone, which is safe only because every
client is pinned to Muse's own callback: an authorization code can never be delivered
anywhere else.
"""

import json
from datetime import timedelta

from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from oauth2_provider.models import AccessToken, Application, Grant, RefreshToken
from oauth2_provider.views import DynamicClientRegistrationView

from luminexa.throttles import MuseRegisterThrottle

ALLOWED_GRANT_TYPES = {'authorization_code', 'refresh_token'}
UNUSED_CLIENT_TTL = timedelta(hours=24)
CLIENT_NAME = 'Muse'


def registration_error(body):
    """Return a description of why this registration is refused, or None to allow it."""
    try:
        data = json.loads(body)
    except (json.JSONDecodeError, ValueError, TypeError):
        return 'Request body must be valid JSON.'
    if not isinstance(data, dict):
        return 'Request body must be a JSON object.'

    redirect_uris = data.get('redirect_uris')
    if not isinstance(redirect_uris, list) or not redirect_uris:
        return 'redirect_uris is required.'
    allowed = set(settings.MUSE_REDIRECT_URIS)
    if not all(isinstance(uri, str) and uri in allowed for uri in redirect_uris):
        return 'Only the Meta Muse callback can be registered.'

    grant_types = data.get('grant_types', ['authorization_code'])
    if not isinstance(grant_types, list) or not set(grant_types) <= ALLOWED_GRANT_TYPES:
        return 'Only authorization_code and refresh_token grants are supported.'

    response_types = data.get('response_types', ['code'])
    if not isinstance(response_types, list) or not set(response_types) <= {'code'}:
        return 'Only the code response type is supported.'
    return None


class MuseRegistrationPermission:
    """DCR_REGISTRATION_PERMISSION_CLASSES entry so the toolkit view enforces the allowlist too."""

    def has_permission(self, request):
        return registration_error(request.body) is None


def prune_unused_clients():
    """Delete registered clients that never got a token, so repeated connects don't pile up."""
    cutoff = timezone.now() - UNUSED_CLIENT_TTL
    in_use = set(
        RefreshToken.objects.filter(application__isnull=False).values_list('application_id', flat=True)
    )
    in_use |= set(
        AccessToken.objects.filter(application__isnull=False, user__isnull=False).values_list(
            'application_id', flat=True
        )
    )
    in_use |= set(Grant.objects.filter(expires__gt=timezone.now()).values_list('application_id', flat=True))
    Application.objects.filter(
        registration_source=Application.RegistrationSource.DCR,
        created__lt=cutoff,
    ).exclude(pk__in=in_use).delete()


@method_decorator(csrf_exempt, name='dispatch')
class MuseClientRegistrationView(DynamicClientRegistrationView):
    def post(self, request, *args, **kwargs):
        throttle = MuseRegisterThrottle()
        if not throttle.allow_request(request, self):
            wait = throttle.wait()
            response = JsonResponse(
                {'error': 'slow_down', 'error_description': 'Too many registrations. Try again later.'},
                status=429,
            )
            if wait:
                response['Retry-After'] = str(int(wait) + 1)
            return response

        error = registration_error(request.body)
        if error:
            code = 'invalid_redirect_uri' if 'redirect' in error or 'callback' in error else 'invalid_client_metadata'
            return JsonResponse({'error': code, 'error_description': error}, status=400)

        prune_unused_clients()
        response = super().post(request, *args, **kwargs)
        if response.status_code == 201:
            client_id = json.loads(response.content).get('client_id')
            Application.objects.filter(client_id=client_id).update(name=CLIENT_NAME)
        return response


def management_not_available(request, *args, **kwargs):
    """RFC 7592 updates skip the registration allowlist, so they are switched off."""
    return JsonResponse({'error': 'not_found'}, status=404)
