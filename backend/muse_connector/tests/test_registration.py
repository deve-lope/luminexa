import base64
import hashlib
import json
import re
import secrets
from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from oauth2_provider.models import Application, RefreshToken
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import User
from businesses.models import Organization, OrganizationMembership
from luminexa.throttles import MuseRegisterThrottle

MUSE_CALLBACK = 'https://agent.meta.ai/api/hatch/oauth/callback'
MUSE_REGISTRATION = {
    'client_name': 'Muse',
    'redirect_uris': [MUSE_CALLBACK],
    'grant_types': ['authorization_code', 'refresh_token'],
    'response_types': ['code'],
    'token_endpoint_auth_method': 'none',
}


def _pkce_pair():
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b'=').decode()


@override_settings(PUBLIC_APP_URL='https://luminexa.example.com', MUSE_REDIRECT_URIS=[MUSE_CALLBACK])
class MuseDynamicRegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.api = APIClient()
        self.owner = User.objects.create_user(
            email='owner-dcr@luminexa.local', password='password123', full_name='Dana Owner'
        )
        org = Organization.objects.create(
            name='DCR Cleaners', slug='dcr-cleaners', service_city='Ottawa', service_state='ON',
            timezone='America/Toronto',
        )
        OrganizationMembership.objects.create(
            organization=org, user=self.owner, role=OrganizationMembership.Role.OWNER
        )

    def _register(self, body):
        return self.api.post('/o/register/', json.dumps(body), content_type='application/json')

    def test_metadata_advertises_registration_for_public_clients(self):
        body = self.api.get('/.well-known/oauth-authorization-server').json()
        self.assertEqual(body['registration_endpoint'], 'https://luminexa.example.com/o/register/')
        self.assertIn('none', body['token_endpoint_auth_methods_supported'])

    def test_muse_registers_and_completes_the_flow_without_a_secret(self):
        response = self._register({**MUSE_REGISTRATION, 'client_name': 'Luminexa Official'})
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertNotIn('client_secret', body)
        app = Application.objects.get(client_id=body['client_id'])
        self.assertEqual(app.client_type, Application.CLIENT_PUBLIC)
        self.assertEqual(app.name, 'Muse')
        self.assertIsNone(app.user)

        verifier, challenge = _pkce_pair()
        token, _ = Token.objects.get_or_create(user=self.owner)
        self.api.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        consent = self.api.post(
            '/api/v1/muse/oauth/consent/',
            {
                'client_id': app.client_id, 'redirect_uri': MUSE_CALLBACK, 'response_type': 'code',
                'state': 's1', 'code_challenge': challenge, 'code_challenge_method': 'S256',
                'scope': 'read', 'action': 'allow',
            },
            format='json',
        )
        self.api.credentials()
        self.assertEqual(consent.status_code, 200, consent.content)
        code = re.search(r'code=([^&]+)', consent.json()['redirect_to']).group(1)

        exchange = self.api.post(
            '/o/token/',
            {
                'grant_type': 'authorization_code', 'code': code, 'redirect_uri': MUSE_CALLBACK,
                'client_id': app.client_id, 'code_verifier': verifier,
            },
        )
        self.assertEqual(exchange.status_code, 200, exchange.content)
        mcp = self.api.post(
            '/mcp/',
            json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f"Bearer {exchange.json()['access_token']}",
        )
        self.assertEqual(mcp.status_code, 200, mcp.content)
        self.assertTrue(mcp.json()['result']['tools'])

    def test_registration_token_cannot_call_mcp(self):
        token = self._register(MUSE_REGISTRATION).json()['registration_access_token']
        mcp = self.api.post(
            '/mcp/',
            json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )
        self.assertIn(mcp.status_code, (401, 403))

    def test_other_redirect_uris_are_refused(self):
        for uris in (['https://evil.example.com/cb'], [MUSE_CALLBACK, 'https://evil.example.com/cb'], []):
            response = self._register({**MUSE_REGISTRATION, 'redirect_uris': uris})
            self.assertEqual(response.status_code, 400, uris)
        self.assertFalse(Application.objects.exists())

    def test_non_code_grants_are_refused(self):
        response = self._register({**MUSE_REGISTRATION, 'grant_types': ['client_credentials']})
        self.assertEqual(response.status_code, 400)
        response = self._register({**MUSE_REGISTRATION, 'response_types': ['token']})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Application.objects.exists())

    def test_registered_client_cannot_be_updated_to_another_redirect(self):
        body = self._register(MUSE_REGISTRATION).json()
        response = self.api.put(
            f"/o/register/{body['client_id']}/",
            json.dumps({**MUSE_REGISTRATION, 'redirect_uris': ['https://evil.example.com/cb']}),
            content_type='application/json',
            HTTP_AUTHORIZATION=f"Bearer {body['registration_access_token']}",
        )
        self.assertEqual(response.status_code, 404)
        app = Application.objects.get(client_id=body['client_id'])
        self.assertEqual(app.redirect_uris, MUSE_CALLBACK)

    def test_unused_clients_are_pruned_on_next_registration(self):
        stale = Application.objects.get(client_id=self._register(MUSE_REGISTRATION).json()['client_id'])
        in_use = Application.objects.get(client_id=self._register(MUSE_REGISTRATION).json()['client_id'])
        manual = Application.objects.create(
            name='Manual', client_type=Application.CLIENT_PUBLIC,
            authorization_grant_type=Application.GRANT_AUTHORIZATION_CODE, redirect_uris=MUSE_CALLBACK,
        )
        RefreshToken.objects.create(user=self.owner, application=in_use, token='r-in-use')
        old = timezone.now() - timedelta(days=2)
        Application.objects.filter(pk__in=[stale.pk, in_use.pk, manual.pk]).update(created=old)

        self.assertEqual(self._register(MUSE_REGISTRATION).status_code, 201)
        self.assertFalse(Application.objects.filter(pk=stale.pk).exists())
        self.assertTrue(Application.objects.filter(pk=in_use.pk).exists())
        self.assertTrue(Application.objects.filter(pk=manual.pk).exists())

    def test_registration_is_rate_limited(self):
        with mock.patch.object(MuseRegisterThrottle, 'rate', '2/hour', create=True):
            self.assertEqual(self._register(MUSE_REGISTRATION).status_code, 201)
            self.assertEqual(self._register(MUSE_REGISTRATION).status_code, 201)
            response = self._register(MUSE_REGISTRATION)
        self.assertEqual(response.status_code, 429)
        self.assertIn('Retry-After', response)
