from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import LoginCode, User
from accounts.otp import OTP_MAX_ATTEMPTS, verify_login_code
from businesses.models import Organization, OrganizationMembership, StaffInvitation
from jobs.models import Booking, Service, ServiceRequestMessage


class AuthorizationHardeningTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email='owner-authz@test.local', password='pass12345', full_name='Owner',
        )
        self.customer = User.objects.create_user(
            email='cust-authz@test.local', password='pass12345', full_name='Cust', phone='5552000002',
        )
        self.stranger = User.objects.create_user(
            email='stranger-authz@test.local', password='pass12345', full_name='Stranger',
            phone='5552000003',
        )
        self.org = Organization.objects.create(
            name='Authz Co', slug='authz-co', profile_public=True, is_active=True,
            booking_policy=Organization.BookingPolicy.INSTANT,
        )
        self.other_org = Organization.objects.create(name='Other Co', slug='other-co')
        OrganizationMembership.objects.create(
            organization=self.org, user=self.owner, role=OrganizationMembership.Role.OWNER,
        )
        OrganizationMembership.objects.create(
            organization=self.other_org, user=self.owner, role=OrganizationMembership.Role.OWNER,
        )
        self.membership = OrganizationMembership.objects.create(
            organization=self.org,
            user=self.customer,
            role=OrganizationMembership.Role.CUSTOMER,
            customer_status=OrganizationMembership.CustomerStatus.APPROVED,
        )
        self.service = Service.objects.create(
            organization=self.org, name='Cut', duration_minutes=60, base_price='20', is_active=True,
        )

    def _post(self, url, data):
        return self.client.post(url, data, format='json', HTTP_HOST='localhost')

    def _patch(self, url, data):
        return self.client.patch(url, data, format='json', HTTP_HOST='localhost')

    def _book_payload(self, customer):
        start = timezone.now() + timedelta(days=2)
        return {
            'organization': self.org.id,
            'service': self.service.id,
            'customer': customer.id,
            'start_at': start.isoformat(),
            'end_at': (start + timedelta(hours=1)).isoformat(),
        }

    def _booking(self):
        start = timezone.now() + timedelta(days=2)
        return Booking.objects.create(
            organization=self.org, service=self.service, customer=self.customer,
            start_at=start, end_at=start + timedelta(hours=1),
            status=Booking.Status.CONFIRMED, source=Booking.Source.CUSTOMER_REQUEST,
        )

    def test_provider_cannot_book_user_who_is_not_their_customer(self):
        self.client.force_authenticate(user=self.owner)
        res = self._post('/api/v1/bookings/', self._book_payload(self.stranger))
        self.assertEqual(res.status_code, 400)
        self.assertNotIn('customer_email', res.data)
        self.assertFalse(
            OrganizationMembership.objects.filter(organization=self.org, user=self.stranger).exists()
        )

    def test_provider_can_book_existing_customer(self):
        self.client.force_authenticate(user=self.owner)
        res = self._post('/api/v1/bookings/', self._book_payload(self.customer))
        self.assertEqual(res.status_code, 201, res.data)

    def test_org_create_ignores_client_slug_and_active_flag(self):
        self.client.force_authenticate(user=self.stranger)
        res = self._post('/api/v1/organizations/', {
            'name': 'Fresh Biz', 'slug': 'authz-co-fake', 'is_active': False,
        })
        self.assertEqual(res.status_code, 201, res.data)
        org = Organization.objects.get(pk=res.data['id'])
        self.assertEqual(org.slug, 'fresh-biz')
        self.assertTrue(org.is_active)

    def test_service_cannot_be_moved_to_another_business(self):
        self.client.force_authenticate(user=self.owner)
        res = self._patch(f'/api/v1/services/{self.service.id}/', {'organization': self.other_org.id})
        self.assertEqual(res.status_code, 403)
        self.service.refresh_from_db()
        self.assertEqual(self.service.organization_id, self.org.id)

    def test_staff_cannot_reassign_booking_via_patch(self):
        booking = self._booking()
        self.client.force_authenticate(user=self.owner)
        res = self._patch(f'/api/v1/bookings/{booking.id}/', {'customer': self.stranger.id})
        self.assertEqual(res.status_code, 403)
        res = self._patch(f'/api/v1/bookings/{booking.id}/', {'service_address': '1 Main St'})
        self.assertEqual(res.status_code, 200, res.data)

    def test_blocked_customer_cannot_message_or_send_requests(self):
        booking = self._booking()
        self.membership.customer_status = OrganizationMembership.CustomerStatus.BLOCKED
        self.membership.save(update_fields=['customer_status'])
        self.client.force_authenticate(user=self.customer)
        res = self._post(f'/api/v1/bookings/{booking.id}/messages/', {'body': 'hello'})
        self.assertEqual(res.status_code, 403)
        res = self._post(f'/api/v1/organizations/{self.org.slug}/service-inquiry/', {'message': 'hi'})
        self.assertEqual(res.status_code, 403)
        self.assertFalse(ServiceRequestMessage.objects.exists())

    def test_oversized_message_is_rejected(self):
        booking = self._booking()
        self.client.force_authenticate(user=self.customer)
        res = self._post(f'/api/v1/bookings/{booking.id}/messages/', {'body': 'x' * 5000})
        self.assertEqual(res.status_code, 400)

    def test_customer_does_not_see_draft_services(self):
        Service.objects.create(
            organization=self.org, name='Draft', duration_minutes=30, base_price='5', is_active=False,
        )
        self.client.force_authenticate(user=self.customer)
        res = self.client.get('/api/v1/services/', HTTP_HOST='localhost')
        names = [s['name'] for s in (res.data.get('results') if isinstance(res.data, dict) else res.data)]
        self.assertEqual(names, ['Cut'])
        self.client.force_authenticate(user=self.owner)
        res = self.client.get('/api/v1/services/', HTTP_HOST='localhost')
        names = {s['name'] for s in (res.data.get('results') if isinstance(res.data, dict) else res.data)}
        self.assertIn('Draft', names)


class OtpAndInviteHardeningTests(TestCase):
    def test_otp_attempt_limit_holds(self):
        LoginCode.objects.create(
            email='otp@test.local',
            code_hash=make_password('123456'),
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        for _ in range(OTP_MAX_ATTEMPTS):
            self.assertFalse(verify_login_code('otp@test.local', '000000'))
        self.assertFalse(verify_login_code('otp@test.local', '123456'))

    def test_otp_code_is_single_use(self):
        LoginCode.objects.create(
            email='otp2@test.local',
            code_hash=make_password('123456'),
            expires_at=timezone.now() + timedelta(minutes=10),
        )
        self.assertTrue(verify_login_code('otp2@test.local', '123456'))
        self.assertFalse(verify_login_code('otp2@test.local', '123456'))

    def test_expired_or_malformed_staff_invite_is_rejected(self):
        owner = User.objects.create_user(email='inv-owner@test.local', password='pass12345', full_name='O')
        staff = User.objects.create_user(email='inv-staff@test.local', password='pass12345', full_name='S')
        org = Organization.objects.create(name='Invite Co', slug='invite-co')
        invite = StaffInvitation.objects.create(organization=org, email=staff.email, invited_by=owner)
        StaffInvitation.objects.filter(pk=invite.pk).update(
            created_at=timezone.now() - timedelta(days=30),
        )
        client = APIClient()
        client.force_authenticate(user=staff)
        res = client.post(
            '/api/v1/accept-staff-invite/', {'token': str(invite.token)},
            format='json', HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 400)
        res = client.post(
            '/api/v1/accept-staff-invite/', {'token': 'not-a-uuid'},
            format='json', HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 400)
        self.assertFalse(OrganizationMembership.objects.filter(organization=org, user=staff).exists())
