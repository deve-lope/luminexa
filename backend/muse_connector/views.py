"""Meta Muse connector: OAuth discovery, consent, and the MCP endpoint.

Flow:
1. Muse reads /.well-known/oauth-protected-resource/mcp/ from the 401 challenge and
   registers itself at /o/register/ (see registration.py).
2. Muse sends the provider to the Luminexa consent page (/connect/muse).
3. The page calls MuseConsentAPIView, which issues a short-lived authorization code.
4. Muse exchanges the code at /o/token/ (PKCE S256) and calls MuseMcpAPIView with a Bearer token.
"""

import json
import logging
import secrets
from datetime import timedelta
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl

from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET
from oauth2_provider.contrib.rest_framework import OAuth2Authentication
from oauth2_provider.models import Application, Grant
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.authentication import CookieTokenAuthentication
from businesses.models import OrganizationMembership
from luminexa.throttles import MuseConsentThrottle, MuseMcpThrottle

from . import tools

logger = logging.getLogger(__name__)

PROTOCOL_VERSION = '2025-06-18'
SERVER_INFO = {'name': 'Luminexa', 'version': '1.0.0'}
REQUIRED_SCOPE = 'read'
AUTH_CODE_TTL = timedelta(minutes=5)
MAX_BATCH_SIZE = 10


def _base_url():
    return settings.PUBLIC_APP_URL.rstrip('/')


def _resource_metadata_url():
    return f'{_base_url()}/.well-known/oauth-protected-resource/mcp/'


@require_GET
def protected_resource_metadata(request):
    """RFC 9728 protected resource metadata for the MCP server."""
    base = _base_url()
    return JsonResponse(
        {
            'resource': f'{base}/mcp/',
            'authorization_servers': [base],
            'bearer_methods_supported': ['header'],
            'scopes_supported': [REQUIRED_SCOPE],
            'resource_name': 'Luminexa',
        }
    )


@require_GET
def authorization_server_metadata(request):
    """RFC 8414 authorization server metadata."""
    base = _base_url()
    return JsonResponse(
        {
            'issuer': base,
            'authorization_endpoint': f'{base}/connect/muse',
            'token_endpoint': f'{base}/o/token/',
            'revocation_endpoint': f'{base}/o/revoke_token/',
            'registration_endpoint': f'{base}/o/register/',
            'response_types_supported': ['code'],
            'grant_types_supported': ['authorization_code', 'refresh_token'],
            'code_challenge_methods_supported': ['S256'],
            'token_endpoint_auth_methods_supported': ['none', 'client_secret_basic', 'client_secret_post'],
            'scopes_supported': [REQUIRED_SCOPE],
        }
    )


def _add_query_params(url, params):
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    query.update({k: v for k, v in params.items() if v is not None})
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _oauth_error(redirect_uri, state, error, description):
    return {
        'redirect_to': _add_query_params(
            redirect_uri,
            {'error': error, 'error_description': description, 'state': state or None},
        )
    }


class MuseConsentAPIView(APIView):
    """Called by the Luminexa consent page after the provider taps Allow or Deny."""

    authentication_classes = [CookieTokenAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = [MuseConsentThrottle]

    def post(self, request):
        data = request.data
        client_id = (data.get('client_id') or '').strip()
        redirect_uri = (data.get('redirect_uri') or '').strip()
        state = data.get('state') or ''
        action = data.get('action') or 'allow'

        app = Application.objects.filter(
            client_id=client_id,
            authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE,
        ).first()
        if app is None:
            return Response(
                {'error': 'invalid_client', 'detail': 'This connector is not recognized.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if redirect_uri not in app.redirect_uris.split():
            return Response(
                {'error': 'invalid_request', 'detail': 'The redirect address does not match this connector.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if action == 'deny':
            return Response(_oauth_error(redirect_uri, state, 'access_denied', 'The owner declined.'))

        if data.get('response_type', 'code') != 'code':
            return Response(_oauth_error(redirect_uri, state, 'unsupported_response_type', 'Only code is supported.'))

        challenge = (data.get('code_challenge') or '').strip()
        if not challenge or data.get('code_challenge_method') != 'S256':
            return Response(_oauth_error(redirect_uri, state, 'invalid_request', 'PKCE with S256 is required.'))

        requested_scopes = set((data.get('scope') or REQUIRED_SCOPE).split())
        if not requested_scopes or not requested_scopes <= {REQUIRED_SCOPE}:
            return Response(_oauth_error(redirect_uri, state, 'invalid_scope', 'Unsupported scope requested.'))

        has_business = OrganizationMembership.objects.filter(
            user=request.user,
            role__in=[OrganizationMembership.Role.OWNER, OrganizationMembership.Role.STAFF],
            organization__is_active=True,
        ).exists()
        if not has_business:
            return Response(
                _oauth_error(
                    redirect_uri,
                    state,
                    'access_denied',
                    'Only owners and staff of a Luminexa business can connect.',
                )
            )

        code = secrets.token_urlsafe(32)
        Grant.objects.create(
            user=request.user,
            application=app,
            code=code,
            expires=timezone.now() + AUTH_CODE_TTL,
            redirect_uri=redirect_uri,
            scope=REQUIRED_SCOPE,
            code_challenge=challenge,
            code_challenge_method='S256',
        )
        return Response(
            {
                'redirect_to': _add_query_params(redirect_uri, {'code': code, 'state': state or None}),
            }
        )


class MuseMcpAPIView(APIView):
    """Streamable HTTP MCP endpoint (JSON responses only, read-only tools)."""

    authentication_classes = [OAuth2Authentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = [MuseMcpThrottle]

    def get_authenticate_header(self, request):
        return f'Bearer resource_metadata="{_resource_metadata_url()}"'

    def get(self, request):
        return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)

    def post(self, request):
        token = request.auth
        if token is None or not token.is_valid([REQUIRED_SCOPE]):
            return Response(
                {'error': 'insufficient_scope'},
                status=status.HTTP_403_FORBIDDEN,
                headers={'WWW-Authenticate': f'Bearer error="insufficient_scope", scope="{REQUIRED_SCOPE}"'},
            )

        payload = request.data
        if isinstance(payload, list):
            if not payload or len(payload) > MAX_BATCH_SIZE:
                return Response(
                    _rpc_error(None, -32600, f'Batch must contain 1 to {MAX_BATCH_SIZE} requests.'),
                    status=status.HTTP_400_BAD_REQUEST,
                )
            replies = [r for r in (self._handle(request, m) for m in payload) if r is not None]
            if not replies:
                return Response(status=status.HTTP_202_ACCEPTED)
            return Response(replies)

        reply = self._handle(request, payload)
        if reply is None:
            return Response(status=status.HTTP_202_ACCEPTED)
        return Response(reply)

    def _handle(self, request, message):
        if not isinstance(message, dict) or message.get('jsonrpc') != '2.0':
            return _rpc_error(None, -32600, 'Invalid Request')

        msg_id = message.get('id')
        method = message.get('method')
        if msg_id is None:
            # Notifications (e.g. notifications/initialized) get no response.
            return None

        params = message.get('params') or {}
        try:
            if method == 'initialize':
                result = {
                    'protocolVersion': PROTOCOL_VERSION,
                    'capabilities': {'tools': {'listChanged': False}},
                    'serverInfo': SERVER_INFO,
                    'instructions': (
                        'Read-only access to the owner\'s Luminexa business: schedule, booking requests, '
                        'service inquiries, services, and a summary.'
                    ),
                }
            elif method == 'ping':
                result = {}
            elif method == 'tools/list':
                result = {'tools': [t['descriptor'] for t in tools.TOOLS.values()]}
            elif method == 'tools/call':
                result = self._call_tool(request, params)
            else:
                return _rpc_error(msg_id, -32601, f'Method not found: {method}')
        except Exception:  # noqa: BLE001 - never leak internals to the client
            logger.exception('Muse MCP method %s failed', method)
            return _rpc_error(msg_id, -32603, 'Internal error')

        return {'jsonrpc': '2.0', 'id': msg_id, 'result': result}

    def _call_tool(self, request, params):
        name = params.get('name')
        arguments = params.get('arguments') or {}
        tool = tools.TOOLS.get(name)
        if tool is None:
            return _tool_result({'error': f'Unknown tool: {name}'}, is_error=True)
        if not isinstance(arguments, dict):
            return _tool_result({'error': 'Arguments must be an object.'}, is_error=True)
        try:
            data = tool['handler'](request.user, arguments)
        except tools.ToolError as exc:
            return _tool_result({'error': str(exc)}, is_error=True)
        return _tool_result(data)


def _tool_result(data, is_error=False):
    return {
        'content': [{'type': 'text', 'text': json.dumps(data, ensure_ascii=False, default=str)}],
        'isError': is_error,
    }


def _rpc_error(msg_id, code, message):
    return {'jsonrpc': '2.0', 'id': msg_id, 'error': {'code': code, 'message': message}}
