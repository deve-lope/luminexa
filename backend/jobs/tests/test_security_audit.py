"""Regression tests for the December security audit fixes."""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from types import SimpleNamespace

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import User
from businesses.models import Organization, OrganizationMembership, StaffInvitation
from jobs.dispatch_services import _invoicing_user, skip_stop
from jobs.gig_seo_views import _script_safe_json
from jobs.message_services import MAX_MESSAGE_LENGTH
from jobs.models import (
    DispatchRoute,
    DispatchRun,
    DispatchRunStop,
    Service,
    ServiceProperty,
    ServiceRegion,
)
from jobs.snow_seed import seed_snow_organization
from jobs.stripe_services import payment_covers_invoice
from luminexa.uploads import validate_chat_attachment, validate_uploaded_image


def _png():
    buf = BytesIO()
    Image.new('RGB', (2, 2), (0, 128, 255)).save(buf, format='PNG')
    return buf.getvalue()


class HelperTests(TestCase):
    def test_json_ld_cannot_close_script_tag(self):
        out = _script_safe_json({'name': '</script><script>alert(1)</script>&'})
        self.assertNotIn('<', out)
        self.assertNotIn('>', out)
        self.assertNotIn('&', out)
        self.assertIn('\\u003C/script\\u003E', out)

    def test_payment_must_cover_invoice_amount_and_currency(self):
        invoice = SimpleNamespace(amount=Decimal('120.00'), currency='CAD')
        self.assertTrue(payment_covers_invoice(invoice, 12000, 'cad'))
        self.assertFalse(payment_covers_invoice(invoice, 100, 'cad'))
        self.assertFalse(payment_covers_invoice(invoice, 12000, 'usd'))

    def test_fake_image_bytes_rejected(self):
        fake = SimpleUploadedFile('x.png', b'<html>not an image</html>', content_type='image/png')
        with self.assertRaises(ValidationError):
            validate_uploaded_image(fake)
        real = SimpleUploadedFile('x.png', _png(), content_type='image/png')
        self.assertIs(validate_uploaded_image(real), real)

    def test_chat_attachment_rejects_html(self):
        page = SimpleUploadedFile('page.html', b'<script>alert(1)</script>', content_type='text/html')
        with self.assertRaises(ValidationError):
            validate_chat_attachment(page)


@override_settings(STRIPE_ENABLED=False, SECURE_SSL_REDIRECT=False)
class ApiAuthzTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email='audit-owner@test.local', password='pass12345', full_name='Owner',
        )
        self.stranger = User.objects.create_user(
            email='audit-stranger@test.local', password='pass12345', full_name='Stranger',
        )
        self.org = Organization.objects.create(
            name='Audit Co', slug='audit-co', is_active=True, profile_public=True,
        )
        OrganizationMembership.objects.create(
            organization=self.org, user=self.owner, role=OrganizationMembership.Role.OWNER,
        )
        self.service = Service.objects.create(
            organization=self.org, name='Clean', duration_minutes=60,
            base_price='50', is_active=True,
        )

    def test_provider_cannot_book_non_customer(self):
        self.client.force_authenticate(self.owner)
        start = timezone.now() + timedelta(days=3)
        res = self.client.post(
            '/api/v1/bookings/',
            {
                'organization': self.org.id,
                'service': self.service.id,
                'customer': self.stranger.id,
                'start_at': start.isoformat(),
                'end_at': (start + timedelta(hours=1)).isoformat(),
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertIn('customer', res.data)

    def test_expired_and_malformed_staff_invites_rejected(self):
        invite = StaffInvitation.objects.create(
            organization=self.org,
            email=self.stranger.email,
            role=OrganizationMembership.Role.STAFF,
            invited_by=self.owner,
        )
        StaffInvitation.objects.filter(pk=invite.pk).update(
            created_at=timezone.now() - timedelta(days=30),
        )
        self.client.force_authenticate(self.stranger)
        for token in (str(invite.token), 'not-a-uuid'):
            res = self.client.post(
                '/api/v1/accept-staff-invite/', {'token': token}, format='json', HTTP_HOST='localhost',
            )
            self.assertEqual(res.status_code, 400, res.data)
        self.assertFalse(
            OrganizationMembership.objects.filter(organization=self.org, user=self.stranger).exists()
        )

    def test_otp_verify_does_not_reveal_password_accounts(self):
        res = self.client.post(
            '/accounts/api/login/otp/verify/',
            {'email': self.owner.email, 'code': '000000'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 400)
        self.assertEqual(str(res.data['detail']), 'Invalid or expired code.')

    def test_calendar_rejects_out_of_range_year(self):
        self.client.force_authenticate(self.stranger)
        res = self.client.get(
            f'/api/v1/public/providers/{self.org.slug}/calendar/?year=99999&month=1',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 400)

    def test_message_length_cap(self):
        from jobs.message_services import post_conversation_message
        from jobs.models import OrgCustomerConversation

        OrganizationMembership.objects.create(
            organization=self.org, user=self.stranger, role=OrganizationMembership.Role.CUSTOMER,
            customer_status=OrganizationMembership.CustomerStatus.APPROVED,
        )
        conv = OrgCustomerConversation.objects.create(organization=self.org, customer=self.stranger)
        with self.assertRaises(ValidationError):
            post_conversation_message(
                conversation=conv, sender=self.stranger, body='x' * (MAX_MESSAGE_LENGTH + 1),
                create_in_app=False,
            )

    def test_blocked_customer_cannot_message(self):
        from rest_framework.exceptions import PermissionDenied

        from jobs.message_services import post_conversation_message
        from jobs.models import OrgCustomerConversation

        OrganizationMembership.objects.create(
            organization=self.org, user=self.stranger, role=OrganizationMembership.Role.CUSTOMER,
            customer_status=OrganizationMembership.CustomerStatus.BLOCKED,
        )
        conv = OrgCustomerConversation.objects.create(organization=self.org, customer=self.stranger)
        with self.assertRaises(PermissionDenied):
            post_conversation_message(
                conversation=conv, sender=self.stranger, body='hi', create_in_app=False,
            )


@override_settings(STRIPE_ENABLED=False, SECURE_SSL_REDIRECT=False)
class DispatchHardeningTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email='dh-owner@test.local', password='pass12345', full_name='DH owner')
        self.crew_user = User.objects.create_user(email='dh-crew@test.local', password='pass12345', full_name='DH crew')
        self.customer = User.objects.create_user(email='dh-cust@test.local', password='pass12345', full_name='DH cust')
        self.org = Organization.objects.create(
            name='DH Snow', slug='dh-snow', subscription_status='active',
            subscription_plan='snow_monthly',
            service_latitude=Decimal('45.421500'), service_longitude=Decimal('-75.697200'),
        )
        OrganizationMembership.objects.create(
            user=self.owner, organization=self.org, role=OrganizationMembership.Role.OWNER,
        )
        seed_snow_organization(self.org)
        self.region = ServiceRegion.objects.get(organization=self.org, name='Main')
        self.crew_m = OrganizationMembership.objects.create(
            user=self.crew_user, organization=self.org, role=OrganizationMembership.Role.CREW,
        )
        prop = ServiceProperty.objects.create(
            organization=self.org, region=self.region, customer=self.customer,
            service_address_line1='1 Test St', service_city='Ottawa',
            latitude=Decimal('45.43'), longitude=Decimal('-75.69'),
            frequency=ServiceProperty.Frequency.SEASONAL,
            contract_start=date.today() - timedelta(days=10),
            contract_end=date.today() + timedelta(days=60),
            house_type=ServiceProperty.HouseType.DETACHED,
            work_type=ServiceProperty.WorkType.DRIVEWAY,
        )
        start = timezone.now()
        self.run = DispatchRun.objects.create(
            organization=self.org, region=self.region, run_date=start.date(),
            scheduled_start=start, status=DispatchRun.Status.SCHEDULED,
        )
        route = DispatchRoute.objects.create(run=self.run, crew_membership=self.crew_m, vehicle_index=0)
        self.stop = DispatchRunStop.objects.create(
            run=self.run, route=route, sequence=0, property=prop, customer=self.customer,
            kind=DispatchRunStop.Kind.SEASONAL, work_type='driveway', house_type='detached',
            service_minutes=10, address_line1=prop.service_address_line1,
            latitude=prop.latitude, longitude=prop.longitude, eta_at=start,
        )

    def test_cannot_skip_stop_on_cancelled_run(self):
        self.run.status = DispatchRun.Status.CANCELLED
        self.run.save(update_fields=['status'])
        with self.assertRaises(ValidationError):
            skip_stop(self.stop, crew_user=self.crew_user)

    def test_cannot_skip_finished_stop(self):
        self.stop.status = DispatchRunStop.Status.DONE
        self.stop.save(update_fields=['status'])
        with self.assertRaises(ValidationError):
            skip_stop(self.stop, crew_user=self.crew_user)

    def test_one_time_invoices_bill_as_owner_not_crew(self):
        self.assertEqual(_invoicing_user(self.run), self.owner)
