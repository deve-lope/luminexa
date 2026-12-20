from datetime import timedelta
import tempfile

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from businesses.models import Organization, OrganizationMembership
from jobs.models import AvailabilitySlot, Booking, CustomerServiceInquiry, Service, ServiceRequestMessage


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    SECURE_SSL_REDIRECT=False,
)

def _png_bytes():
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new('RGB', (1, 1), (255, 0, 0)).save(buf, format='PNG')
    return buf.getvalue()


class CustomerConversationsAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email='owner-conv@test.local',
            password='password123',
            full_name='Owner',
            phone='5551000001',
            public_ref='cus9101',
        )
        self.customer = User.objects.create_user(
            email='customer-conv@test.local',
            password='password123',
            full_name='Customer',
            phone='5551000002',
            public_ref='cus9102',
        )
        self.stranger = User.objects.create_user(
            email='stranger-conv@test.local',
            password='password123',
            full_name='Stranger',
            phone='5551000003',
            public_ref='cus9103',
        )
        self.org = Organization.objects.create(
            name='Conv Co',
            slug='conv-co',
            booking_policy=Organization.BookingPolicy.APPROVAL,
            profile_public=True,
            is_active=True,
            public_ref='pro9101',
        )
        OrganizationMembership.objects.create(
            organization=self.org,
            user=self.owner,
            role=OrganizationMembership.Role.OWNER,
        )
        self.service = Service.objects.create(
            organization=self.org,
            name='Deep clean',
            duration_minutes=60,
            base_price='80.00',
            is_active=True,
            allow_request=True,
        )
        start = timezone.now() + timedelta(days=2)
        end = start + timedelta(hours=1)
        self.slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=start,
            end_at=end,
            status=AvailabilitySlot.Status.OPEN,
        )
        self.booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=start,
            end_at=end,
            status=Booking.Status.CONFIRMED,
            service_address='123 Main St',
        )
        self.inquiry = CustomerServiceInquiry.objects.create(
            organization=self.org,
            customer=self.customer,
            service=self.service,
            message='Need a quote',
            service_address='123 Main St',
        )

    def test_requires_authentication(self):
        res = self.client.get('/api/v1/me/conversations/', HTTP_HOST='localhost')
        self.assertIn(res.status_code, (401, 403))

    def test_only_returns_customer_owned_threads(self):
        ServiceRequestMessage.objects.create(
            booking=self.booking,
            sender=self.owner,
            body='We confirmed your booking.',
        )
        self.client.force_authenticate(user=self.stranger)
        res = self.client.get('/api/v1/me/conversations/', HTTP_HOST='localhost')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['count'], 0)
        self.assertEqual(res.data['results'], [])

    def test_mixed_booking_and_inquiry_ordered_by_latest_message(self):
        older = timezone.now() - timedelta(hours=2)
        newer = timezone.now() - timedelta(minutes=5)

        booking_msg = ServiceRequestMessage.objects.create(
            booking=self.booking,
            sender=self.owner,
            body='Older booking note',
        )
        ServiceRequestMessage.objects.filter(pk=booking_msg.pk).update(created_at=older)

        inquiry_msg = ServiceRequestMessage.objects.create(
            inquiry=self.inquiry,
            sender=self.customer,
            body='Newer inquiry reply with enough text for a preview',
        )
        ServiceRequestMessage.objects.filter(pk=inquiry_msg.pk).update(created_at=newer)

        # Extra older message on booking should not create a second summary.
        extra = ServiceRequestMessage.objects.create(
            booking=self.booking,
            sender=self.customer,
            body='Even older booking chatter',
        )
        ServiceRequestMessage.objects.filter(pk=extra.pk).update(
            created_at=older - timedelta(hours=1),
        )

        self.client.force_authenticate(user=self.customer)
        res = self.client.get('/api/v1/me/conversations/', HTTP_HOST='localhost')
        self.assertEqual(res.status_code, 200)
        # One thread per provider (booking + inquiry share the same org↔customer chat).
        self.assertEqual(res.data['count'], 1)
        results = res.data['results']
        self.assertEqual(results[0]['kind'], 'direct')
        self.assertEqual(results[0]['organization_slug'], 'conv-co')
        self.assertEqual(results[0]['subject'], 'Conv Co')
        self.assertIn('Newer inquiry reply', results[0]['last_message_preview'])
        self.assertEqual(results[0]['last_sender_name'], 'Customer')
        # Latest message is from the customer → not unread for customer.
        self.assertFalse(results[0]['has_unread'])
        self.assertEqual(res.data['unread_count'], 0)

        # Provider-authored older booking note would be unread if it were latest;
        # with customer as latest, open booking messages and ensure conversation loads.
        open_res = self.client.get(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(open_res.status_code, 200)
        messages = open_res.data['results'] if isinstance(open_res.data, dict) else open_res.data
        bodies = [m['body'] for m in messages if m.get('kind') == 'text']
        self.assertIn('Older booking note', bodies)
        self.assertIn('Newer inquiry reply with enough text for a preview', bodies)
        self.assertIn('messaging_blocked', open_res.data)

    def test_opening_messages_marks_customer_thread_read(self):
        ServiceRequestMessage.objects.create(
            booking=self.booking,
            sender=self.owner,
            body='Hello from the shop',
        )
        self.client.force_authenticate(user=self.customer)
        list_before = self.client.get('/api/v1/me/conversations/', HTTP_HOST='localhost')
        self.assertTrue(list_before.data['results'][0]['has_unread'])
        self.assertEqual(list_before.data['unread_count'], 1)

        open_res = self.client.get(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(open_res.status_code, 200)

        list_after = self.client.get('/api/v1/me/conversations/', HTTP_HOST='localhost')
        self.assertFalse(list_after.data['results'][0]['has_unread'])
        self.assertEqual(list_after.data['unread_count'], 0)

    def test_conversation_thread_includes_active_bookings_and_live_card_status(self):
        from jobs.message_services import ensure_booking_card
        from jobs.models import OrgCustomerConversation

        ensure_booking_card(booking=self.booking, sender=self.customer)
        conv = OrgCustomerConversation.objects.get(
            organization=self.org,
            customer=self.customer,
        )

        self.client.force_authenticate(user=self.customer)
        res = self.client.get(
            f'/api/v1/conversations/{conv.id}/messages/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertIn('results', res.data)
        self.assertIn('active_bookings', res.data)
        self.assertIn('active_inquiries', res.data)
        self.assertEqual(len(res.data['active_bookings']), 1)
        self.assertEqual(res.data['active_bookings'][0]['booking_id'], self.booking.id)
        self.assertEqual(res.data['active_bookings'][0]['status'], Booking.Status.CONFIRMED)

        cards = [m for m in res.data['results'] if m.get('kind') == 'booking_card']
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]['card']['status'], Booking.Status.CONFIRMED)

        self.booking.status = Booking.Status.COMPLETED
        self.booking.save(update_fields=['status', 'updated_at'])

        res_after = self.client.get(
            f'/api/v1/conversations/{conv.id}/messages/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res_after.status_code, 200, res_after.data)
        self.assertEqual(res_after.data['active_bookings'], [])
        cards_after = [m for m in res_after.data['results'] if m.get('kind') == 'booking_card']
        self.assertEqual(len(cards_after), 1)
        self.assertEqual(cards_after[0]['card']['status'], Booking.Status.COMPLETED)

    @override_settings(MEDIA_ROOT=tempfile.gettempdir())
    def test_conversation_message_with_file_attachment(self):
        from jobs.message_services import ensure_booking_card
        from jobs.models import OrgCustomerConversation

        ensure_booking_card(booking=self.booking, sender=self.customer)
        conv = OrgCustomerConversation.objects.get(
            organization=self.org,
            customer=self.customer,
        )
        self.client.force_authenticate(user=self.customer)
        upload = SimpleUploadedFile(
            'notes.txt',
            b'hello from chat',
            content_type='text/plain',
        )
        res = self.client.post(
            f'/api/v1/conversations/{conv.id}/messages/',
            {'body': 'See attached', 'attachment': upload},
            format='multipart',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertTrue(res.data.get('attachment_url'))
        # Storage may suffix the name when a file with the same name already exists.
        self.assertRegex(res.data.get('attachment_name'), r'^notes(_\w+)?\.txt$')
        self.assertFalse(res.data.get('attachment_is_image'))
        self.assertEqual(res.data.get('body'), 'See attached')

        # Attachment-only is allowed.
        img = SimpleUploadedFile(
            'photo.png',
            _png_bytes(),
            content_type='image/png',
        )
        res_img = self.client.post(
            f'/api/v1/conversations/{conv.id}/messages/',
            {'attachment': img},
            format='multipart',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res_img.status_code, 201, res_img.data)
        self.assertTrue(res_img.data.get('attachment_is_image'))
        self.assertTrue(res_img.data.get('attachment_url'))

    def test_own_message_read_status_updates_when_peer_opens(self):
        from jobs.message_services import ensure_booking_card
        from jobs.models import OrgCustomerConversation

        ensure_booking_card(booking=self.booking, sender=self.customer)
        conv = OrgCustomerConversation.objects.get(
            organization=self.org,
            customer=self.customer,
        )
        self.client.force_authenticate(user=self.customer)
        sent = self.client.post(
            f'/api/v1/conversations/{conv.id}/messages/',
            {'body': 'Are you free tomorrow?'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(sent.status_code, 201, sent.data)
        self.assertEqual(sent.data.get('read_status'), 'sent')

        # Provider opens the thread → customer should see Read on refresh.
        self.client.force_authenticate(user=self.owner)
        opened = self.client.get(
            f'/api/v1/conversations/{conv.id}/messages/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(opened.status_code, 200, opened.data)

        self.client.force_authenticate(user=self.customer)
        refreshed = self.client.get(
            f'/api/v1/conversations/{conv.id}/messages/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(refreshed.status_code, 200, refreshed.data)
        mine = [m for m in refreshed.data['results'] if m.get('body') == 'Are you free tomorrow?']
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0].get('read_status'), 'read')


@override_settings(
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
    SECURE_SSL_REDIRECT=False,
)
class ProviderConversationsAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            email='owner-pconv@test.local',
            password='password123',
            full_name='Owner',
            phone='5552000001',
            public_ref='cus9201',
        )
        self.customer = User.objects.create_user(
            email='customer-pconv@test.local',
            password='password123',
            full_name='Customer',
            phone='5552000002',
            public_ref='cus9202',
        )
        self.org = Organization.objects.create(
            name='Prov Conv Co',
            slug='prov-conv-co',
            booking_policy=Organization.BookingPolicy.APPROVAL,
            profile_public=True,
            is_active=True,
            public_ref='pro9201',
            subscription_status='active',
        )
        OrganizationMembership.objects.create(
            organization=self.org,
            user=self.owner,
            role=OrganizationMembership.Role.OWNER,
        )
        self.service = Service.objects.create(
            organization=self.org,
            name='Tune up',
            duration_minutes=60,
            base_price='90.00',
            is_active=True,
        )
        start = timezone.now() + timedelta(days=2)
        end = start + timedelta(hours=1)
        self.slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=start,
            end_at=end,
            status=AvailabilitySlot.Status.OPEN,
        )
        self.booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=start,
            end_at=end,
            status=Booking.Status.CONFIRMED,
            service_address='456 Oak St',
        )

    def test_customer_message_creates_provider_notification_and_unread(self):
        from jobs.models import ProviderNotification

        mail.outbox.clear()
        self.client.force_authenticate(user=self.customer)
        res = self.client.post(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            {'body': 'Can you arrive earlier?'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, res.data)

        # Customer→provider chat: in-app only (no email spam).
        self.assertEqual(len(mail.outbox), 0)

        note = ProviderNotification.objects.filter(
            organization=self.org,
            kind=ProviderNotification.Kind.NEW_MESSAGE,
        ).first()
        self.assertIsNotNone(note)
        self.assertIn('Customer', note.message)
        self.assertEqual(note.booking_id, self.booking.id)
        self.assertIn(f'/provider/{self.org.slug}/messages?', note.link_path)
        self.assertTrue(
            'conversation=' in note.link_path or f'booking={self.booking.id}' in note.link_path,
        )

        self.client.force_authenticate(user=self.owner)
        inbox = self.client.get(
            f'/api/v1/organizations/{self.org.slug}/conversations/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(inbox.status_code, 200)
        self.assertEqual(inbox.data['count'], 1)
        self.assertEqual(inbox.data['unread_count'], 1)
        self.assertTrue(inbox.data['results'][0]['has_unread'])

        open_res = self.client.get(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(open_res.status_code, 200)

        inbox_after = self.client.get(
            f'/api/v1/organizations/{self.org.slug}/conversations/',
            HTTP_HOST='localhost',
        )
        self.assertFalse(inbox_after.data['results'][0]['has_unread'])
        self.assertEqual(inbox_after.data['unread_count'], 0)

    def test_repeat_customer_messages_coalesce_provider_notification(self):
        """One undismissed new_message alert per conversation; text + time refresh."""
        from jobs.models import ProviderNotification

        self.client.force_authenticate(user=self.customer)
        first = self.client.post(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            {'body': 'First ping'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(first.status_code, 201, first.data)
        note = ProviderNotification.objects.get(
            organization=self.org,
            kind=ProviderNotification.Kind.NEW_MESSAGE,
            dismissed_at__isnull=True,
        )
        first_created = note.created_at
        self.assertIn('sent you a message', note.message)

        ProviderNotification.objects.filter(pk=note.pk).update(
            created_at=timezone.now() - timedelta(hours=3),
        )
        note.refresh_from_db()
        aged_created = note.created_at

        second = self.client.post(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            {'body': 'Second ping'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(second.status_code, 201, second.data)

        open_notes = ProviderNotification.objects.filter(
            organization=self.org,
            kind=ProviderNotification.Kind.NEW_MESSAGE,
            dismissed_at__isnull=True,
        )
        self.assertEqual(open_notes.count(), 1)
        note.refresh_from_db()
        self.assertIn('sent you 2 messages', note.message)
        self.assertGreater(note.created_at, aged_created)
        self.assertGreaterEqual(note.created_at, first_created)

        for i in range(3, 11):
            res = self.client.post(
                f'/api/v1/bookings/{self.booking.id}/messages/',
                {'body': f'Ping {i}'},
                format='json',
                HTTP_HOST='localhost',
            )
            self.assertEqual(res.status_code, 201, res.data)

        self.assertEqual(open_notes.count(), 1)
        note.refresh_from_db()
        self.assertIn('sent you 10 messages', note.message)

    def test_provider_message_creates_customer_notification(self):
        from jobs.models import CustomerNotification

        mail.outbox.clear()
        self.client.force_authenticate(user=self.owner)
        res = self.client.post(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            {'body': 'We will be there at 9.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, res.data)

        note = CustomerNotification.objects.filter(
            customer=self.customer,
            kind=CustomerNotification.Kind.NEW_MESSAGE,
        ).first()
        self.assertIsNotNone(note)
        self.assertTrue(note.link_path.startswith('/customer/messages?conversation='))

        # First provider→customer message in a quiet thread still emails.
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.customer.email])
        self.assertIn('New message', mail.outbox[0].subject)

        self.client.force_authenticate(user=self.customer)
        inbox = self.client.get('/api/v1/me/conversations/', HTTP_HOST='localhost')
        self.assertTrue(inbox.data['results'][0]['has_unread'])
        self.assertEqual(inbox.data['unread_count'], 1)

    def test_provider_chat_email_cooldown_skips_followups_within_two_hours(self):
        from jobs.models import CustomerNotification, ServiceRequestMessage

        mail.outbox.clear()
        self.client.force_authenticate(user=self.owner)
        first = self.client.post(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            {'body': 'On our way.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(len(mail.outbox), 1)

        second = self.client.post(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            {'body': 'Five minutes out.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(second.status_code, 201, second.data)
        # Still one email — follow-ups stay in-app/push during the cooldown.
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(
            CustomerNotification.objects.filter(
                customer=self.customer,
                kind=CustomerNotification.Kind.NEW_MESSAGE,
            ).count(),
            2,
        )

        # After the cooldown window, the next staff message emails again.
        ServiceRequestMessage.objects.filter(
            booking=self.booking,
            kind=ServiceRequestMessage.Kind.TEXT,
        ).update(created_at=timezone.now() - timedelta(hours=2, minutes=1))
        mail.outbox.clear()
        third = self.client.post(
            f'/api/v1/bookings/{self.booking.id}/messages/',
            {'body': 'Parking now.'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(third.status_code, 201, third.data)
        self.assertEqual(len(mail.outbox), 1)
