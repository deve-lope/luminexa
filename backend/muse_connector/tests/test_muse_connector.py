import base64
import hashlib
import json
import re
import secrets
from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from oauth2_provider.models import Application
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import User
from businesses.models import Organization, OrganizationMembership
from jobs.models import Booking, CustomerServiceInquiry, Service

REDIRECT = 'https://muse.example.com/callback'


def _pkce_pair():
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b'=').decode()
    return verifier, challenge


@override_settings(PUBLIC_APP_URL='https://luminexa.example.com')
class MuseConnectorTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email='owner-muse@luminexa.local', password='password123', full_name='Olivia Owner'
        )
        self.customer = User.objects.create_user(
            email='cust-muse@luminexa.local', password='password123', full_name='Carl Customer'
        )
        self.other_owner = User.objects.create_user(
            email='other-muse@luminexa.local', password='password123', full_name='Other Owner'
        )
        self.org = Organization.objects.create(
            name='Muse Cleaners',
            slug='muse-cleaners',
            service_city='Ottawa',
            service_state='ON',
            timezone='America/Toronto',
        )
        self.other_org = Organization.objects.create(
            name='Someone Else Plumbing',
            slug='someone-else',
            service_city='Toronto',
            service_state='ON',
            timezone='America/Toronto',
        )
        OrganizationMembership.objects.create(
            organization=self.org, user=self.owner, role=OrganizationMembership.Role.OWNER
        )
        OrganizationMembership.objects.create(
            organization=self.other_org, user=self.other_owner, role=OrganizationMembership.Role.OWNER
        )
        OrganizationMembership.objects.create(
            organization=self.org,
            user=self.customer,
            role=OrganizationMembership.Role.CUSTOMER,
            customer_status=OrganizationMembership.CustomerStatus.APPROVED,
        )
        self.service = Service.objects.create(
            organization=self.org,
            name='Deep clean',
            duration_minutes=120,
            pricing_type=Service.PricingType.FIXED,
            base_price=Decimal('150.00'),
            is_active=True,
        )
        self.other_service = Service.objects.create(
            organization=self.other_org,
            name='Secret pipe job',
            duration_minutes=60,
            pricing_type=Service.PricingType.FIXED,
            base_price=Decimal('90.00'),
            is_active=True,
        )
        now = timezone.now()
        self.today_booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            start_at=now + timedelta(hours=2),
            end_at=now + timedelta(hours=4),
            status=Booking.Status.CONFIRMED,
            service_address='12 Elm St',
        )
        Booking.objects.create(
            organization=self.other_org,
            service=self.other_service,
            customer=self.customer,
            start_at=now + timedelta(hours=2),
            end_at=now + timedelta(hours=3),
            status=Booking.Status.CONFIRMED,
        )
        Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            start_at=now + timedelta(days=2),
            end_at=now + timedelta(days=2, hours=2),
            status=Booking.Status.REQUESTED,
        )
        CustomerServiceInquiry.objects.create(
            organization=self.org,
            customer=self.customer,
            service_label='Window washing',
            message='Can you do 3 windows on Friday?',
        )

        out = StringIO()
        call_command('create_muse_oauth_client', '--redirect-uri', REDIRECT, stdout=out)
        self.client_id = re.search(r'client_id: (\S+)', out.getvalue()).group(1)
        self.client_secret = re.search(r'client_secret: (\S+)', out.getvalue()).group(1)

        self.api = APIClient()

    # ---- helpers -------------------------------------------------------

    def _token_auth(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        return f'Token {token.key}'

    def _consent(self, user, challenge, action='allow', **overrides):
        body = {
            'client_id': self.client_id,
            'redirect_uri': REDIRECT,
            'response_type': 'code',
            'state': 'xyz',
            'code_challenge': challenge,
            'code_challenge_method': 'S256',
            'scope': 'read',
            'action': action,
        }
        body.update(overrides)
        self.api.credentials(HTTP_AUTHORIZATION=self._token_auth(user))
        response = self.api.post('/api/v1/muse/oauth/consent/', body, format='json')
        self.api.credentials()
        return response

    def _exchange(self, code, verifier):
        return self.api.post(
            '/o/token/',
            {
                'grant_type': 'authorization_code',
                'code': code,
                'redirect_uri': REDIRECT,
                'client_id': self.client_id,
                'client_secret': self.client_secret,
                'code_verifier': verifier,
            },
        )

    def _get_access_token(self, user=None):
        verifier, challenge = _pkce_pair()
        response = self._consent(user or self.owner, challenge)
        self.assertEqual(response.status_code, 200, response.content)
        code = re.search(r'code=([^&]+)', response.json()['redirect_to']).group(1)
        token_response = self._exchange(code, verifier)
        self.assertEqual(token_response.status_code, 200, token_response.content)
        return token_response.json()['access_token']

    def _mcp(self, token, method, params=None, msg_id=1):
        payload = {'jsonrpc': '2.0', 'id': msg_id, 'method': method}
        if params is not None:
            payload['params'] = params
        return self.api.post(
            '/mcp/',
            json.dumps(payload),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )

    def _tool(self, token, name, arguments=None):
        response = self._mcp(
            token, 'tools/call', {'name': name, 'arguments': arguments or {}}
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['result']

    # ---- discovery -----------------------------------------------------

    def test_protected_resource_metadata_points_at_mcp_and_server(self):
        response = self.api.get('/.well-known/oauth-protected-resource/mcp/')
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['resource'], 'https://luminexa.example.com/mcp/')
        self.assertEqual(body['authorization_servers'], ['https://luminexa.example.com'])

    def test_authorization_server_metadata_requires_pkce_and_has_token_endpoint(self):
        body = self.api.get('/.well-known/oauth-authorization-server').json()
        self.assertEqual(body['token_endpoint'], 'https://luminexa.example.com/o/token/')
        self.assertEqual(body['authorization_endpoint'], 'https://luminexa.example.com/connect/muse')
        self.assertEqual(body['code_challenge_methods_supported'], ['S256'])

    def test_mcp_without_token_returns_401_with_resource_metadata(self):
        response = self.api.post(
            '/mcp/',
            json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
            content_type='application/json',
        )
        self.assertEqual(response.status_code, 401)
        self.assertIn(
            'resource_metadata="https://luminexa.example.com/.well-known/oauth-protected-resource/mcp/"',
            response['WWW-Authenticate'],
        )

    # ---- consent -------------------------------------------------------

    def test_consent_requires_login(self):
        _, challenge = _pkce_pair()
        self.api.credentials()
        response = self.api.post(
            '/api/v1/muse/oauth/consent/',
            {'client_id': self.client_id, 'redirect_uri': REDIRECT, 'code_challenge': challenge,
             'code_challenge_method': 'S256'},
            format='json',
        )
        self.assertEqual(response.status_code, 401)

    def test_consent_rejects_unregistered_redirect_uri(self):
        _, challenge = _pkce_pair()
        response = self._consent(self.owner, challenge, redirect_uri='https://evil.example.com/cb')
        self.assertEqual(response.status_code, 400)

    def test_consent_requires_pkce_s256(self):
        response = self._consent(self.owner, 'abc', code_challenge_method='plain')
        self.assertIn('error=invalid_request', response.json()['redirect_to'])

    def test_consent_denied_redirects_with_access_denied(self):
        _, challenge = _pkce_pair()
        response = self._consent(self.owner, challenge, action='deny')
        self.assertIn('error=access_denied', response.json()['redirect_to'])
        self.assertIn('state=xyz', response.json()['redirect_to'])

    def test_customer_without_business_cannot_connect(self):
        stranger = User.objects.create_user(
            email='stranger-muse@luminexa.local', password='password123', full_name='Stranger'
        )
        _, challenge = _pkce_pair()
        response = self._consent(stranger, challenge)
        self.assertIn('error=access_denied', response.json()['redirect_to'])

    def test_full_flow_issues_token_and_rejects_wrong_verifier(self):
        verifier, challenge = _pkce_pair()
        response = self._consent(self.owner, challenge)
        code = re.search(r'code=([^&]+)', response.json()['redirect_to']).group(1)

        bad = self._exchange(code, 'wrong-verifier-' + secrets.token_urlsafe(40))
        self.assertEqual(bad.status_code, 400)

        # The code was consumed by the failed attempt; a fresh flow must succeed.
        verifier, challenge = _pkce_pair()
        response = self._consent(self.owner, challenge)
        code = re.search(r'code=([^&]+)', response.json()['redirect_to']).group(1)
        good = self._exchange(code, verifier)
        self.assertEqual(good.status_code, 200, good.content)
        self.assertIn('access_token', good.json())

    # ---- MCP -----------------------------------------------------------

    def test_initialize_and_tools_list(self):
        token = self._get_access_token()
        init = self._mcp(token, 'initialize', {'protocolVersion': '2025-06-18'})
        self.assertEqual(init.json()['result']['serverInfo']['name'], 'Luminexa')

        self.assertEqual(
            self.api.post(
                '/mcp/',
                json.dumps({'jsonrpc': '2.0', 'method': 'notifications/initialized'}),
                content_type='application/json',
                HTTP_AUTHORIZATION=f'Bearer {token}',
            ).status_code,
            202,
        )

        names = {t['name'] for t in self._mcp(token, 'tools/list').json()['result']['tools']}
        self.assertEqual(
            names,
            {'get_today_schedule', 'list_pending_requests', 'list_services', 'get_business_summary'},
        )

    def test_tools_are_scoped_to_the_owners_business(self):
        token = self._get_access_token()

        schedule = json.loads(self._tool(token, 'get_today_schedule')['content'][0]['text'])
        services_in_schedule = {b['business'] for b in schedule['bookings']}
        self.assertEqual(services_in_schedule, {'Muse Cleaners'})
        self.assertEqual(len(schedule['bookings']), 1)
        self.assertEqual(schedule['bookings'][0]['customer_name'], 'Carl Customer')
        self.assertNotIn('email', json.dumps(schedule))

        services = json.loads(self._tool(token, 'list_services')['content'][0]['text'])
        self.assertEqual([s['name'] for s in services['services']], ['Deep clean'])

        pending = json.loads(self._tool(token, 'list_pending_requests')['content'][0]['text'])
        self.assertEqual(len(pending['booking_requests']), 1)
        self.assertEqual(pending['service_inquiries'][0]['service'], 'Window washing')

        summary = json.loads(self._tool(token, 'get_business_summary')['content'][0]['text'])
        self.assertEqual(summary['businesses'][0]['jobs_today'], 1)
        self.assertEqual(summary['businesses'][0]['pending_booking_requests'], 1)

    def test_unknown_business_slug_is_an_error_not_a_leak(self):
        token = self._get_access_token()
        result = self._tool(token, 'get_today_schedule', {'organization_slug': 'someone-else'})
        self.assertTrue(result['isError'])
        self.assertNotIn('Secret pipe job', json.dumps(result))

    def test_unknown_tool_and_method_are_reported(self):
        token = self._get_access_token()
        self.assertTrue(self._tool(token, 'delete_everything')['isError'])
        body = self._mcp(token, 'resources/list').json()
        self.assertEqual(body['error']['code'], -32601)

    def test_token_without_read_scope_is_rejected(self):
        token = self._get_access_token()
        from oauth2_provider.models import AccessToken
        AccessToken.objects.filter(token=token).update(scope='')
        response = self._mcp(token, 'tools/list')
        self.assertIn(response.status_code, (401, 403))

    def test_get_on_mcp_is_not_allowed(self):
        token = self._get_access_token()
        response = self.api.get('/mcp/', HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(response.status_code, 405)

    def test_oversized_or_empty_batch_is_rejected(self):
        token = self._get_access_token()
        empty = self.api.post(
            '/mcp/', json.dumps([]), content_type='application/json', HTTP_AUTHORIZATION=f'Bearer {token}'
        )
        self.assertEqual(empty.status_code, 400)

        too_big = [{'jsonrpc': '2.0', 'id': i, 'method': 'ping'} for i in range(11)]
        over = self.api.post(
            '/mcp/', json.dumps(too_big), content_type='application/json', HTTP_AUTHORIZATION=f'Bearer {token}'
        )
        self.assertEqual(over.status_code, 400)


class CreateMuseClientCommandTests(TestCase):
    def test_rejects_plain_http_redirect(self):
        from django.core.management.base import CommandError

        with self.assertRaises(CommandError):
            call_command('create_muse_oauth_client', '--redirect-uri', 'http://example.com/cb', stdout=StringIO())

    def test_public_client_has_no_secret(self):
        out = StringIO()
        call_command(
            'create_muse_oauth_client', '--redirect-uri', REDIRECT, '--public', '--name', 'Public', stdout=out
        )
        self.assertNotIn('client_secret', out.getvalue())
        app = Application.objects.get(name='Public')
        self.assertEqual(app.client_type, Application.CLIENT_PUBLIC)
