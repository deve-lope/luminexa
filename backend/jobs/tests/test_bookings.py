from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from businesses.models import Organization, OrganizationMembership
from jobs.models import AvailabilitySlot, Booking, BookingStatusEvent, Invoice, ProviderNotification, Service, ServiceRequestMessage


@override_settings(SECURE_SSL_REDIRECT=False)
class BookingLifecycleTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.provider = User.objects.create_user(
            email='provider@test.local',
            password='password123',
            full_name='Provider',
            phone='5550000001',
        )
        self.customer = User.objects.create_user(
            email='customer@test.local',
            password='password123',
            full_name='Customer',
            phone='5550000002',
        )
        self.org = Organization.objects.create(
            name='Test Co',
            slug='test-co',
            booking_policy=Organization.BookingPolicy.APPROVAL,
            profile_public=True,
            is_active=True,
        )
        OrganizationMembership.objects.create(
            organization=self.org,
            user=self.provider,
            role=OrganizationMembership.Role.OWNER,
        )
        self.service = Service.objects.create(
            organization=self.org,
            name='Oil change',
            duration_minutes=60,
            base_price='49.00',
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

    def _auth(self, user):
        self.client.force_authenticate(user=user)

    def test_customer_request_and_provider_accept(self):
        self._auth(self.customer)
        res = self.client.post(
            '/api/v1/bookings/',
            {
                'slot_id': self.slot.id,
                'customer_notes': 'Please call first',
                'service_address': '1 Test Street',
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201)
        booking_id = res.data['id']
        booking = Booking.objects.get(pk=booking_id)
        self.assertEqual(booking.status, Booking.Status.REQUESTED)

        self._auth(self.provider)
        accept = self.client.post(f'/api/v1/bookings/{booking_id}/accept/', HTTP_HOST='localhost')
        self.assertEqual(accept.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        # The booking card (posted as the customer) precedes the approval, so
        # select the automated text message rather than the first in the thread.
        msg = ServiceRequestMessage.objects.filter(
            booking=booking, kind=ServiceRequestMessage.Kind.TEXT,
        ).first()
        self.assertIsNotNone(msg)
        self.assertEqual(msg.sender_id, self.provider.id)
        self.assertIn('approved', msg.body.lower())
        self.assertIn('Oil change', msg.body)

    def test_customer_cancel_confirmed_booking(self):
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self.slot.status = AvailabilitySlot.Status.BOOKED
        self.slot.save()

        self._auth(self.customer)
        res = self.client.post(f'/api/v1/bookings/{booking.id}/cancel/', HTTP_HOST='localhost')
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CANCELLED)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.status, AvailabilitySlot.Status.OPEN)

    def test_provider_cannot_start_or_complete_booking_two_days_early(self):
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.PROVIDER_DIRECT,
        )
        self._auth(self.provider)
        start = self.client.post(f'/api/v1/bookings/{booking.id}/start/', HTTP_HOST='localhost')
        self.assertEqual(start.status_code, 400)
        complete = self.client.post(f'/api/v1/bookings/{booking.id}/complete/', HTTP_HOST='localhost')
        self.assertEqual(complete.status_code, 400)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)

    def test_provider_complete_booking(self):
        start = timezone.now() + timedelta(hours=2)
        end = start + timedelta(hours=1)
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            start_at=start,
            end_at=end,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.PROVIDER_DIRECT,
        )
        self._auth(self.provider)
        res = self.client.post(f'/api/v1/bookings/{booking.id}/complete/', HTTP_HOST='localhost')
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.COMPLETED)
        self.assertTrue(hasattr(booking, 'invoice') or Invoice.objects.filter(booking=booking).exists())

    def test_provider_start_booking_within_six_hours(self):
        start = timezone.now() + timedelta(hours=2)
        end = start + timedelta(hours=1)
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            start_at=start,
            end_at=end,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.PROVIDER_DIRECT,
        )
        self._auth(self.provider)
        res = self.client.post(f'/api/v1/bookings/{booking.id}/start/', HTTP_HOST='localhost')
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.IN_PROGRESS)

    def test_customer_reschedule_confirmed_booking(self):
        new_start = timezone.now() + timedelta(days=3)
        new_end = new_start + timedelta(hours=1)
        new_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=new_start,
            end_at=new_end,
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self.slot.status = AvailabilitySlot.Status.BOOKED
        self.slot.save()

        self._auth(self.customer)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/reschedule/',
            {'slot_id': new_slot.id},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        self.slot.refresh_from_db()
        new_slot.refresh_from_db()
        self.assertEqual(booking.availability_slot_id, new_slot.id)
        self.assertEqual(booking.start_at, new_slot.start_at)
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertEqual(booking.prior_start_at, self.slot.start_at)
        self.assertFalse(booking.awaiting_customer_acceptance)
        self.assertEqual(self.slot.status, AvailabilitySlot.Status.OPEN)
        self.assertEqual(new_slot.status, AvailabilitySlot.Status.PENDING)

        self._auth(self.provider)
        accept = self.client.post(
            f'/api/v1/bookings/{booking.id}/accept/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(accept.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertIsNone(booking.prior_start_at)

    def test_customer_reschedule_unconfirmed_booking(self):
        new_start = timezone.now() + timedelta(days=4)
        new_end = new_start + timedelta(hours=1)
        new_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=new_start,
            end_at=new_end,
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.REQUESTED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self.slot.status = AvailabilitySlot.Status.PENDING
        self.slot.save()

        self._auth(self.customer)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/reschedule/',
            {'slot_id': new_slot.id},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertEqual(booking.availability_slot_id, new_slot.id)
        self.slot.refresh_from_db()
        new_slot.refresh_from_db()
        self.assertEqual(self.slot.status, AvailabilitySlot.Status.OPEN)
        self.assertEqual(new_slot.status, AvailabilitySlot.Status.PENDING)

    def test_customer_reschedule_on_instant_org_still_needs_approval(self):
        self.org.booking_policy = Organization.BookingPolicy.INSTANT
        self.org.save()
        new_start = timezone.now() + timedelta(days=5)
        new_end = new_start + timedelta(hours=1)
        new_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=new_start,
            end_at=new_end,
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self.slot.status = AvailabilitySlot.Status.BOOKED
        self.slot.save()

        self._auth(self.customer)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/reschedule/',
            {'slot_id': new_slot.id},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        new_slot.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertEqual(new_slot.status, AvailabilitySlot.Status.PENDING)

    def test_provider_can_accept_customer_reschedule_on_quote_booking(self):
        """After customer reschedules a confirmed quote job, staff can accept without re-quoting."""
        self.service.pricing_type = Service.PricingType.QUOTE
        self.service.save(update_fields=['pricing_type'])
        old_start = self.slot.start_at
        new_start = timezone.now() + timedelta(days=5)
        new_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=new_start,
            end_at=new_start + timedelta(hours=1),
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
            quote_amount='120.00',
            quoted_at=timezone.now(),
        )
        self.slot.status = AvailabilitySlot.Status.BOOKED
        self.slot.save()

        # Fresh quote request still cannot be approved without a price.
        bare = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=None,
            start_at=new_start + timedelta(days=1),
            end_at=new_start + timedelta(days=1, hours=1),
            status=Booking.Status.REQUESTED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self._auth(self.provider)
        blocked = self.client.post(f'/api/v1/bookings/{bare.id}/accept/', HTTP_HOST='localhost')
        self.assertEqual(blocked.status_code, 400)

        self._auth(self.customer)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/reschedule/',
            {'slot_id': new_slot.id},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertEqual(str(booking.quote_amount), '120.00')
        self.assertEqual(booking.prior_start_at, old_start)

        self._auth(self.provider)
        accept = self.client.post(
            f'/api/v1/bookings/{booking.id}/accept/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(accept.status_code, 200, getattr(accept, 'data', accept.content))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(str(booking.quote_amount), '120.00')
        self.assertIsNone(booking.prior_start_at)

    def test_provider_reschedule_on_instant_org_proposes_new_time(self):
        """Instant booking does not let staff move a confirmed job unilaterally."""
        self.org.booking_policy = Organization.BookingPolicy.INSTANT
        self.org.save()
        new_start = timezone.now() + timedelta(days=6)
        new_end = new_start + timedelta(hours=1)
        new_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=new_start,
            end_at=new_end,
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self.slot.status = AvailabilitySlot.Status.BOOKED
        self.slot.save()

        self._auth(self.provider)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/reschedule/',
            {'slot_id': new_slot.id},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        new_slot.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertTrue(booking.awaiting_customer_acceptance)
        self.assertEqual(new_slot.status, AvailabilitySlot.Status.PENDING)

    def test_provider_reschedule_on_approval_org_proposes_new_time(self):
        self.org.booking_policy = Organization.BookingPolicy.APPROVAL
        self.org.save()
        new_start = timezone.now() + timedelta(days=7)
        new_end = new_start + timedelta(hours=1)
        new_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=new_start,
            end_at=new_end,
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.REQUESTED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self.slot.status = AvailabilitySlot.Status.PENDING
        self.slot.save()

        self._auth(self.provider)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/reschedule/',
            {'slot_id': new_slot.id},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        new_slot.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertTrue(booking.awaiting_customer_acceptance)
        self.assertEqual(new_slot.status, AvailabilitySlot.Status.PENDING)

    def test_provider_incomplete_schedule_later(self):
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.IN_PROGRESS,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self.slot.status = AvailabilitySlot.Status.BOOKED
        self.slot.save()

        self._auth(self.provider)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/incomplete/',
            {'note': 'Waiting on a part'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.NEEDS_RETURN)
        msg = ServiceRequestMessage.objects.filter(booking=booking).order_by('-id').first()
        self.assertIsNotNone(msg)
        self.assertIn('could not be finished', msg.body.lower())
        self.assertIn('Waiting on a part', msg.body)

    def test_provider_incomplete_with_return_visit_slot(self):
        return_start = timezone.now() + timedelta(days=5)
        return_end = return_start + timedelta(hours=1)
        return_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=return_start,
            end_at=return_end,
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.IN_PROGRESS,
            source=Booking.Source.CUSTOMER_REQUEST,
            service_address='123 Main St',
        )
        self.slot.status = AvailabilitySlot.Status.BOOKED
        self.slot.save()

        self._auth(self.provider)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/incomplete/',
            {'slot_id': return_slot.id, 'note': 'Finish install'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn('return_booking', res.data)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.NEEDS_RETURN)
        child = Booking.objects.get(pk=res.data['return_booking']['id'])
        self.assertEqual(child.parent_booking_id, booking.id)
        self.assertEqual(child.status, Booking.Status.CONFIRMED)
        self.assertEqual(child.service_address, '123 Main St')
        return_slot.refresh_from_db()
        self.assertEqual(return_slot.status, AvailabilitySlot.Status.BOOKED)
        msg = ServiceRequestMessage.objects.filter(booking=booking).order_by('-id').first()
        self.assertIsNotNone(msg)
        self.assertIn('return visit is scheduled', msg.body.lower())

    def test_schedule_return_visit_from_needs_return(self):
        return_start = timezone.now() + timedelta(days=6)
        return_end = return_start + timedelta(hours=1)
        return_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=return_start,
            end_at=return_end,
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.NEEDS_RETURN,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self._auth(self.provider)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/return-visit/',
            {'slot_id': return_slot.id},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        child = Booking.objects.get(pk=res.data['return_booking']['id'])
        self.assertEqual(child.parent_booking_id, booking.id)
        self.assertEqual(child.status, Booking.Status.CONFIRMED)

    def test_customer_batch_book_two_services(self):
        oil = Service.objects.create(
            organization=self.org,
            name='Oil change',
            duration_minutes=30,
            base_price='40.00',
            is_active=True,
        )
        tyre = Service.objects.create(
            organization=self.org,
            name='Tyre change',
            duration_minutes=45,
            base_price='60.00',
            is_active=True,
        )
        start = timezone.now() + timedelta(days=3)
        slot_a = AvailabilitySlot.objects.create(
            organization=self.org,
            service=oil,
            start_at=start,
            end_at=start + timedelta(minutes=30),
            status=AvailabilitySlot.Status.OPEN,
        )
        slot_b = AvailabilitySlot.objects.create(
            organization=self.org,
            service=tyre,
            start_at=start + timedelta(hours=1),
            end_at=start + timedelta(hours=1, minutes=45),
            status=AvailabilitySlot.Status.OPEN,
        )
        self._auth(self.customer)
        res = self.client.post(
            '/api/v1/bookings/batch/',
            {
                'service_address': 'K1A0B1 Ottawa ON',
                'customer_notes': 'Please call on arrival',
                'bookings': [
                    {'slot_id': slot_a.id, 'service': oil.id},
                    {'slot_id': slot_b.id, 'service': tyre.id},
                ],
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(len(res.data), 2)
        names = sorted(b['service_name'] for b in res.data)
        self.assertEqual(names, ['Oil change', 'Tyre change'])
        slot_a.refresh_from_db()
        slot_b.refresh_from_db()
        self.assertEqual(slot_a.status, AvailabilitySlot.Status.PENDING)
        self.assertEqual(slot_b.status, AvailabilitySlot.Status.PENDING)

    def test_customer_combined_visit_books_sum_of_durations(self):
        """Multi-service checkout: one start time, contiguous window = sum of durations."""
        oil = Service.objects.create(
            organization=self.org,
            name='Oil',
            duration_minutes=60,
            base_price='40.00',
            is_active=True,
        )
        tyre = Service.objects.create(
            organization=self.org,
            name='Tyres',
            duration_minutes=120,
            base_price='80.00',
            is_active=True,
        )
        start = timezone.now() + timedelta(days=4)
        # Contiguous open coverage for a 3-hour combined window (via abutting 60-min slots).
        for offset in (0, 60, 120):
            AvailabilitySlot.objects.create(
                organization=self.org,
                service=oil,
                start_at=start + timedelta(minutes=offset),
                end_at=start + timedelta(minutes=offset + 60),
                status=AvailabilitySlot.Status.OPEN,
            )

        self._auth(self.customer)
        cal = self.client.get(
            f'/api/v1/public/providers/{self.org.slug}/combined-calendar/',
            {
                'services': f'{oil.id},{tyre.id}',
                'year': start.year,
                'month': start.month,
            },
            HTTP_HOST='localhost',
        )
        self.assertEqual(cal.status_code, 200, cal.data)
        self.assertEqual(cal.data['duration_minutes'], 180)
        self.assertTrue(cal.data['combined'])
        day_key = timezone.localtime(start).strftime('%Y-%m-%d')
        day_slots = cal.data['slots_by_day'].get(day_key) or []
        self.assertTrue(any(s.get('available') for s in day_slots), day_slots)

        res = self.client.post(
            '/api/v1/bookings/batch/',
            {
                'combined': True,
                'start_at': start.isoformat(),
                'services': [oil.id, tyre.id],
                'service_address': 'K1A0B1 Ottawa ON',
                'customer_notes': 'Do both together',
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(len(res.data), 2)
        bookings = list(Booking.objects.filter(customer=self.customer).order_by('start_at'))
        # Prefer the two just created (may have others from other tests in same class — filter by services)
        pair = [b for b in bookings if b.service_id in (oil.id, tyre.id)]
        self.assertEqual(len(pair), 2)
        self.assertEqual(pair[0].service_id, oil.id)
        self.assertEqual(pair[1].service_id, tyre.id)
        self.assertEqual(pair[0].start_at, start)
        self.assertEqual(pair[0].end_at, start + timedelta(minutes=60))
        self.assertEqual(pair[1].start_at, start + timedelta(minutes=60))
        self.assertEqual(pair[1].end_at, start + timedelta(minutes=180))

    def test_combined_visit_rejects_when_window_too_short(self):
        short = Service.objects.create(
            organization=self.org,
            name='Quick',
            duration_minutes=60,
            base_price='20.00',
            is_active=True,
        )
        long = Service.objects.create(
            organization=self.org,
            name='Long',
            duration_minutes=120,
            base_price='50.00',
            is_active=True,
        )
        start = timezone.now() + timedelta(days=5)
        # Only 1 hour of open coverage — not enough for 3 hours.
        AvailabilitySlot.objects.create(
            organization=self.org,
            service=short,
            start_at=start,
            end_at=start + timedelta(minutes=60),
            status=AvailabilitySlot.Status.OPEN,
        )
        self._auth(self.customer)
        res = self.client.post(
            '/api/v1/bookings/batch/',
            {
                'combined': True,
                'start_at': start.isoformat(),
                'services': [short.id, long.id],
                'service_address': '1 Main',
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 400, res.data)

    def test_concurrent_capacity_allows_two_bookings_same_slot(self):
        self.org.concurrent_capacity = 2
        self.org.booking_policy = Organization.BookingPolicy.INSTANT
        self.org.save(update_fields=['concurrent_capacity', 'booking_policy'])
        customer2 = User.objects.create_user(
            email='customer2@test.local',
            password='password123',
            full_name='Customer Two',
            phone='5550000003',
        )

        self._auth(self.customer)
        res1 = self.client.post(
            '/api/v1/bookings/',
            {'slot_id': self.slot.id, 'service_address': '1 Main St'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res1.status_code, 201, res1.data)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.status, AvailabilitySlot.Status.OPEN)
        self.assertEqual(self.slot.remaining_capacity(), 1)

        self._auth(customer2)
        res2 = self.client.post(
            '/api/v1/bookings/',
            {'slot_id': self.slot.id, 'service_address': '2 Main St'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res2.status_code, 201, res2.data)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.status, AvailabilitySlot.Status.BOOKED)
        self.assertEqual(self.slot.remaining_capacity(), 0)

        customer3 = User.objects.create_user(
            email='customer3@test.local',
            password='password123',
            full_name='Customer Three',
            phone='5550000004',
        )
        self._auth(customer3)
        res3 = self.client.post(
            '/api/v1/bookings/',
            {'slot_id': self.slot.id, 'service_address': '3 Main St'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res3.status_code, 400)

    def test_owner_can_update_concurrent_capacity(self):
        self._auth(self.provider)
        res = self.client.patch(
            f'/api/v1/organizations/{self.org.slug}/',
            {'concurrent_capacity': 3},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200)
        self.org.refresh_from_db()
        self.assertEqual(self.org.concurrent_capacity, 3)

    def test_default_capacity_rejects_second_simultaneous_booking(self):
        """Default concurrent_capacity is 1 — second booking on the same slot fails."""
        self.assertEqual(self.org.concurrent_capacity, 1)
        self.org.booking_policy = Organization.BookingPolicy.INSTANT
        self.org.save(update_fields=['booking_policy'])
        customer2 = User.objects.create_user(
            email='customer2-default@test.local',
            password='password123',
            full_name='Customer Two',
            phone='5550000005',
        )

        self._auth(self.customer)
        res1 = self.client.post(
            '/api/v1/bookings/',
            {'slot_id': self.slot.id, 'service_address': '1 Main St'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res1.status_code, 201, res1.data)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.remaining_capacity(), 0)
        self.assertFalse(self.slot.is_bookable())

        self._auth(customer2)
        res2 = self.client.post(
            '/api/v1/bookings/',
            {'slot_id': self.slot.id, 'service_address': '2 Main St'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res2.status_code, 400)

    def test_cancel_frees_capacity_seat_when_concurrent(self):
        """Canceling one of two occupying bookings frees a seat; slot stays bookable."""
        self.org.concurrent_capacity = 2
        self.org.booking_policy = Organization.BookingPolicy.INSTANT
        self.org.save(update_fields=['concurrent_capacity', 'booking_policy'])
        customer2 = User.objects.create_user(
            email='customer2-cancel@test.local',
            password='password123',
            full_name='Customer Two',
            phone='5550000006',
        )

        self._auth(self.customer)
        res1 = self.client.post(
            '/api/v1/bookings/',
            {'slot_id': self.slot.id, 'service_address': '1 Main St'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res1.status_code, 201, res1.data)
        booking1_id = res1.data['id']

        self._auth(customer2)
        res2 = self.client.post(
            '/api/v1/bookings/',
            {'slot_id': self.slot.id, 'service_address': '2 Main St'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res2.status_code, 201, res2.data)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.remaining_capacity(), 0)

        self._auth(self.customer)
        cancel = self.client.post(
            f'/api/v1/bookings/{booking1_id}/cancel/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(cancel.status_code, 200, cancel.data)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.remaining_capacity(), 1)
        self.assertTrue(self.slot.is_bookable())
        self.assertEqual(self.slot.status, AvailabilitySlot.Status.OPEN)

        customer3 = User.objects.create_user(
            email='customer3-cancel@test.local',
            password='password123',
            full_name='Customer Three',
            phone='5550000007',
        )
        self._auth(customer3)
        res3 = self.client.post(
            '/api/v1/bookings/',
            {'slot_id': self.slot.id, 'service_address': '3 Main St'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res3.status_code, 201, res3.data)

    def test_customer_calendar_available_when_one_of_two_seats_filled(self):
        """Public calendar keeps the slot available while remaining_capacity > 0."""
        self.org.concurrent_capacity = 2
        self.org.booking_policy = Organization.BookingPolicy.INSTANT
        self.org.save(update_fields=['concurrent_capacity', 'booking_policy'])

        Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        self.slot.refresh_status(save=True)
        self.assertEqual(self.slot.status, AvailabilitySlot.Status.OPEN)
        self.assertEqual(self.slot.remaining_capacity(), 1)

        self._auth(self.customer)
        local_start = timezone.localtime(self.slot.start_at)
        res = self.client.get(
            f'/api/v1/public/providers/{self.org.slug}/services/{self.service.id}/calendar/',
            {'year': local_start.year, 'month': local_start.month},
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 200, res.data)
        found = None
        for slots in (res.data.get('slots_by_day') or {}).values():
            for s in slots:
                if s['id'] == self.slot.id:
                    found = s
                    break
        self.assertIsNotNone(found)
        self.assertTrue(found['available'])
        self.assertEqual(found['capacity'], 2)
        self.assertEqual(found['occupied_count'], 1)
        self.assertEqual(found['remaining_capacity'], 1)

    def test_provider_time_change_requires_customer_accept(self):
        new_start = timezone.now() + timedelta(days=5)
        new_end = new_start + timedelta(hours=1)
        new_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=new_start,
            end_at=new_end,
            status=AvailabilitySlot.Status.OPEN,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=self.slot,
            start_at=self.slot.start_at,
            end_at=self.slot.end_at,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
            service_address='12 Main St',
        )
        old_start = booking.start_at

        self._auth(self.provider)
        res = self.client.post(
            f'/api/v1/bookings/{booking.id}/reschedule/',
            {'slot_id': new_slot.id},
            format='json',
            HTTP_HOST='localhost',
            secure=True,
        )
        self.assertEqual(res.status_code, 200, getattr(res, 'data', res.content))
        booking.refresh_from_db()
        self.assertEqual(booking.availability_slot_id, new_slot.id)
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertTrue(booking.awaiting_customer_acceptance)
        self.assertEqual(booking.prior_start_at, old_start)

        self._auth(self.customer)
        accept = self.client.post(
            f'/api/v1/bookings/{booking.id}/accept-time-change/',
            HTTP_HOST='localhost',
            secure=True,
        )
        self.assertEqual(accept.status_code, 200, getattr(accept, 'data', accept.content))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertFalse(booking.awaiting_customer_acceptance)
        self.assertIsNone(booking.prior_start_at)

        # Provider may propose another time after the customer accepted.
        later_start = timezone.now() + timedelta(days=8)
        later_slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=later_start,
            end_at=later_start + timedelta(hours=1),
            status=AvailabilitySlot.Status.OPEN,
        )
        self._auth(self.provider)
        again = self.client.post(
            f'/api/v1/bookings/{booking.id}/reschedule/',
            {'slot_id': later_slot.id},
            format='json',
            HTTP_HOST='localhost',
            secure=True,
        )
        self.assertEqual(again.status_code, 200, getattr(again, 'data', again.content))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertTrue(booking.awaiting_customer_acceptance)
        self.assertEqual(booking.availability_slot_id, later_slot.id)

        # Staff must not "Approve" their own pending time proposal.
        blocked = self.client.post(
            f'/api/v1/bookings/{booking.id}/accept/',
            HTTP_HOST='localhost',
            secure=True,
        )
        self.assertEqual(blocked.status_code, 400, getattr(blocked, 'data', blocked.content))
        booking.refresh_from_db()
        self.assertTrue(booking.awaiting_customer_acceptance)
        self.assertEqual(booking.status, Booking.Status.REQUESTED)

    def test_public_customer_view_token_shows_booking_without_login(self):
        self._make_customer_member()
        self._auth(self.provider)
        res = self.client.post(
            '/api/v1/bookings/',
            {
                'organization': self.org.id,
                'service': self.service.id,
                'customer': self.customer.id,
                'start_at': self.slot.start_at.isoformat(),
                'end_at': self.slot.end_at.isoformat(),
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, getattr(res, 'data', res.content))
        token = res.data.get('customer_view_token')
        self.assertTrue(token)
        self.assertIn('/b/', res.data.get('customer_view_url') or '')

        self.client.force_authenticate(user=None)
        public = self.client.get(f'/api/v1/public/bookings/{token}/', HTTP_HOST='localhost')
        self.assertEqual(public.status_code, 200)
        self.assertEqual(public.data['service_name'], 'Oil change')
        self.assertEqual(public.data['organization_name'], 'Test Co')
        self.assertEqual(public.data['organization_slug'], self.org.slug)
        self.assertEqual(public.data['reference'], f"BK-{public.data['id']:05d}")
        self.assertIn('service_duration_minutes', public.data)
        self.assertIn('organization_logo_url', public.data)
        self.assertNotIn('customer_email', public.data)
        self.assertNotIn('customer_phone', public.data)
        self.assertNotIn('email', public.data)

        missing = self.client.get('/api/v1/public/bookings/not-a-real-token/', HTTP_HOST='localhost')
        self.assertEqual(missing.status_code, 404)

    @patch('jobs.notifications.send_booking_email')
    def test_provider_books_new_caller_creates_account(self, _email):
        start = timezone.now() + timedelta(days=4)
        end = start + timedelta(hours=1)
        self._auth(self.provider)
        res = self.client.post(
            '/api/v1/bookings/',
            {
                'organization': self.org.id,
                'service': self.service.id,
                'full_name': 'New Caller',
                'email': 'newcaller@test.local',
                'phone': '5550199',
                'start_at': start.isoformat(),
                'end_at': end.isoformat(),
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, getattr(res, 'data', res.content))
        caller = User.objects.get(email='newcaller@test.local')
        self.assertEqual(caller.full_name, 'New Caller')
        self.assertFalse(caller.has_usable_password())
        booking = Booking.objects.get(pk=res.data['id'])
        self.assertEqual(booking.customer_id, caller.id)
        self.assertEqual(booking.source, Booking.Source.PROVIDER_DIRECT)
        self.assertEqual(booking.status, Booking.Status.REQUESTED)
        self.assertTrue(booking.awaiting_customer_acceptance)
        self.assertEqual(booking.service_address, '')
        self.assertIsNotNone(booking.availability_slot_id)
        booking.availability_slot.refresh_from_db()
        self.assertEqual(booking.availability_slot.start_at, booking.start_at)
        self.assertEqual(booking.availability_slot.end_at, booking.end_at)
        membership = OrganizationMembership.objects.get(
            organization=self.org,
            user=caller,
            role=OrganizationMembership.Role.CUSTOMER,
        )
        self.assertEqual(
            membership.customer_status,
            OrganizationMembership.CustomerStatus.APPROVED,
        )
        self.assertIn('/b/', res.data.get('customer_view_url') or '')

    @patch('jobs.notifications.send_booking_email')
    def test_provider_books_new_caller_links_existing_email(self, _email):
        start = timezone.now() + timedelta(days=5)
        end = start + timedelta(hours=1)
        self._auth(self.provider)
        res = self.client.post(
            '/api/v1/bookings/',
            {
                'organization': self.org.id,
                'service': self.service.id,
                'full_name': 'Customer Alias',
                'email': self.customer.email,
                'start_at': start.isoformat(),
                'end_at': end.isoformat(),
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, getattr(res, 'data', res.content))
        booking = Booking.objects.get(pk=res.data['id'])
        self.assertEqual(booking.customer_id, self.customer.id)
        self.assertEqual(User.objects.filter(email__iexact=self.customer.email).count(), 1)

    def _make_customer_member(self):
        OrganizationMembership.objects.get_or_create(
            organization=self.org,
            user=self.customer,
            defaults={'role': OrganizationMembership.Role.CUSTOMER},
        )

    def _provider_direct_token(self):
        self._make_customer_member()
        start = timezone.now() + timedelta(days=5)
        end = start + timedelta(hours=1)
        self._auth(self.provider)
        res = self.client.post(
            '/api/v1/bookings/',
            {
                'organization': self.org.id,
                'service': self.service.id,
                'customer': self.customer.id,
                'start_at': start.isoformat(),
                'end_at': end.isoformat(),
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 201, getattr(res, 'data', res.content))
        return res.data['id'], res.data['customer_view_token']

    def test_customer_confirms_provider_invite_with_address(self):
        booking_id, token = self._provider_direct_token()
        self.client.logout()
        structured = (
            'Country: Canada\n'
            'Province: Ontario\n'
            'City: Ottawa\n'
            'Address 1: 77 Pine Rd\n'
            'Postal code: K1A0B1'
        )
        confirm = self.client.post(
            f'/api/v1/public/bookings/{token}/',
            {'service_address': structured},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(confirm.status_code, 200, getattr(confirm, 'data', confirm.content))
        booking = Booking.objects.get(pk=booking_id)
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertFalse(booking.awaiting_customer_acceptance)
        self.assertEqual(booking.service_address, structured)
        self.assertFalse(confirm.data.get('needs_customer_confirm'))

    def test_customer_confirm_rejects_incomplete_address(self):
        _booking_id, token = self._provider_direct_token()
        self.client.logout()
        confirm = self.client.post(
            f'/api/v1/public/bookings/{token}/',
            {'service_address': '77 Pine Rd'},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(confirm.status_code, 400, getattr(confirm, 'data', confirm.content))
        self.assertIn('service_address', confirm.data)

    def test_provider_book_existing_customer_uses_saved_address(self):
        saved = (
            'Country: Canada\n'
            'Province: Ontario\n'
            'City: Ottawa\n'
            'Address 1: 12 Maple Ave\n'
            'Postal code: K1A0B1'
        )
        self.customer.default_service_address = saved
        self.customer.save(update_fields=['default_service_address'])

        booking_id, token = self._provider_direct_token()
        booking = Booking.objects.get(pk=booking_id)
        self.assertEqual(booking.service_address, saved)

        self.client.logout()
        public = self.client.get(f'/api/v1/public/bookings/{token}/', HTTP_HOST='localhost')
        self.assertEqual(public.status_code, 200)
        self.assertTrue(public.data['needs_customer_confirm'])
        self.assertTrue(public.data['needs_job_address'])
        self.assertEqual(public.data['saved_service_address'], saved)

        confirm = self.client.post(
            f'/api/v1/public/bookings/{token}/',
            {},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(confirm.status_code, 200, getattr(confirm, 'data', confirm.content))
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.CONFIRMED)
        self.assertEqual(booking.service_address, saved)

    def test_provider_cannot_book_staff_email_as_new_caller(self):
        start = timezone.now() + timedelta(days=6)
        end = start + timedelta(hours=1)
        self._auth(self.provider)
        res = self.client.post(
            '/api/v1/bookings/',
            {
                'organization': self.org.id,
                'service': self.service.id,
                'full_name': 'Provider Self',
                'email': self.provider.email,
                'start_at': start.isoformat(),
                'end_at': end.isoformat(),
            },
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(res.status_code, 400, getattr(res, 'data', res.content))

    def test_customer_reports_attendance_after_appointment(self):
        start = timezone.now() - timedelta(hours=3)
        end = start + timedelta(hours=1)
        slot = AvailabilitySlot.objects.create(
            organization=self.org,
            service=self.service,
            start_at=start,
            end_at=end,
            status=AvailabilitySlot.Status.BOOKED,
        )
        booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            availability_slot=slot,
            start_at=start,
            end_at=end,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        future_start = timezone.now() + timedelta(hours=1)
        future_end = future_start + timedelta(hours=1)
        future_booking = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            start_at=future_start,
            end_at=future_end,
            status=Booking.Status.CONFIRMED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )

        self._auth(self.customer)
        blocked = self.client.post(
            f'/api/v1/bookings/{future_booking.id}/report-attendance/',
            {'showed_up': True},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(blocked.status_code, 400)

        detail = self.client.get(f'/api/v1/bookings/{booking.id}/', HTTP_HOST='localhost')
        self.assertEqual(detail.status_code, 200)
        self.assertTrue(detail.data['needs_attendance_prompt'])

        yes = self.client.post(
            f'/api/v1/bookings/{booking.id}/report-attendance/',
            {'showed_up': True},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(yes.status_code, 200)
        booking.refresh_from_db()
        self.assertIsNotNone(booking.customer_confirmed_attendance_at)
        self.assertFalse(yes.data['needs_attendance_prompt'])

        booking.customer_confirmed_attendance_at = None
        booking.save(update_fields=['customer_confirmed_attendance_at', 'updated_at'])

        no = self.client.post(
            f'/api/v1/bookings/{booking.id}/report-attendance/',
            {'showed_up': False},
            format='json',
            HTTP_HOST='localhost',
        )
        self.assertEqual(no.status_code, 200)
        booking.refresh_from_db()
        self.assertIsNotNone(booking.customer_reported_no_show_at)
        self.assertFalse(no.data['needs_attendance_prompt'])
        self.assertTrue(
            BookingStatusEvent.objects.filter(
                booking=booking,
                action=BookingStatusEvent.Action.CUSTOMER_NO_SHOW_REPORTED,
            ).exists()
        )
        self.assertTrue(
            ProviderNotification.objects.filter(
                organization=self.org,
                booking=booking,
                kind=ProviderNotification.Kind.CUSTOMER_REPORTED_NO_SHOW,
            ).exists()
        )

        completed = Booking.objects.create(
            organization=self.org,
            service=self.service,
            customer=self.customer,
            start_at=start - timedelta(days=1),
            end_at=end - timedelta(days=1),
            status=Booking.Status.COMPLETED,
            source=Booking.Source.CUSTOMER_REQUEST,
        )
        completed_detail = self.client.get(
            f'/api/v1/bookings/{completed.id}/',
            HTTP_HOST='localhost',
        )
        self.assertEqual(completed_detail.status_code, 200)
        self.assertFalse(completed_detail.data['needs_attendance_prompt'])
