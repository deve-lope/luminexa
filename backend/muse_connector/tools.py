"""Read-only MCP tools exposed to Meta Muse.

Every tool only returns data for businesses where the signed-in user is an
owner or staff member. Tools never change bookings, send messages, or return
contact details (phone, email) to keep the surface small.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone as dj_timezone

from businesses.models import OrganizationMembership
from jobs.models import Booking, CustomerServiceInquiry, Service

MAX_TEXT = 300
MAX_RESULTS = 100
OPEN_BOOKING_STATUSES = [
    Booking.Status.CONFIRMED,
    Booking.Status.IN_PROGRESS,
    Booking.Status.NEEDS_RETURN,
]


class ToolError(Exception):
    """Raised for user-facing tool errors (returned to Muse as isError)."""


def _clip(text):
    text = (text or '').strip()
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - 1] + '…'


def _business_orgs(user, organization_slug=None):
    memberships = OrganizationMembership.objects.filter(
        user=user,
        role__in=[OrganizationMembership.Role.OWNER, OrganizationMembership.Role.STAFF],
        organization__is_active=True,
    ).select_related('organization')
    if organization_slug:
        memberships = memberships.filter(organization__slug=organization_slug)
    orgs = [m.organization for m in memberships]
    if not orgs:
        raise ToolError(
            'No Luminexa business found for this account. Only owners and staff can use this connector.'
        )
    return orgs


def _local_day_bounds(org):
    tz = ZoneInfo(org.timezone or 'America/New_York')
    now_local = dj_timezone.now().astimezone(tz)
    start = datetime.combine(now_local.date(), datetime.min.time(), tzinfo=tz)
    return start, start + timedelta(days=1), tz


def _iso_local(dt, tz):
    return dt.astimezone(tz).isoformat(timespec='minutes')


def _booking_row(booking, org, tz):
    return {
        'business': org.name,
        'booking_id': booking.id,
        'start': _iso_local(booking.start_at, tz),
        'end': _iso_local(booking.end_at, tz),
        'service': booking.service.name,
        'status': booking.status,
        'customer_name': booking.customer.full_name,
        'service_address': _clip(booking.service_address),
        'customer_notes': _clip(booking.customer_notes),
    }


def get_today_schedule(user, arguments):
    orgs = _business_orgs(user, arguments.get('organization_slug'))
    results = []
    for org in orgs:
        start, end, tz = _local_day_bounds(org)
        bookings = (
            Booking.objects.filter(
                organization=org,
                start_at__gte=start,
                start_at__lt=end,
                status__in=OPEN_BOOKING_STATUSES,
            )
            .select_related('service', 'customer')
            .order_by('start_at')[:MAX_RESULTS]
        )
        results.extend(_booking_row(b, org, tz) for b in bookings)
    return {'bookings': results}


def list_pending_requests(user, arguments):
    orgs = _business_orgs(user, arguments.get('organization_slug'))
    booking_requests = []
    inquiries = []
    for org in orgs:
        _, _, tz = _local_day_bounds(org)
        requests_qs = (
            Booking.objects.filter(organization=org, status=Booking.Status.REQUESTED)
            .select_related('service', 'customer')
            .order_by('start_at')[:MAX_RESULTS]
        )
        for b in requests_qs:
            booking_requests.append(
                {
                    'business': org.name,
                    'booking_id': b.id,
                    'requested_start': _iso_local(b.start_at, tz),
                    'service': b.service.name,
                    'customer_name': b.customer.full_name,
                    'service_address': _clip(b.service_address),
                    'customer_notes': _clip(b.customer_notes),
                }
            )
        inquiry_qs = (
            CustomerServiceInquiry.objects.filter(
                organization=org,
                status=CustomerServiceInquiry.Status.PENDING,
                dismissed_at__isnull=True,
            )
            .select_related('customer')
            .order_by('-created_at')[:MAX_RESULTS]
        )
        for i in inquiry_qs:
            inquiries.append(
                {
                    'business': org.name,
                    'inquiry_id': i.id,
                    'service': i.service_label or 'General request',
                    'customer_name': i.customer.full_name,
                    'message': _clip(i.message),
                    'preferred_date': i.preferred_date.isoformat() if i.preferred_date else None,
                    'received_at': i.created_at.isoformat(),
                }
            )
    return {'booking_requests': booking_requests, 'service_inquiries': inquiries}


def list_services(user, arguments):
    orgs = _business_orgs(user, arguments.get('organization_slug'))
    services = []
    for org in orgs:
        for s in Service.objects.filter(organization=org, is_active=True).order_by('sort_order', 'name')[:MAX_RESULTS]:
            services.append(
                {
                    'business': org.name,
                    'service_id': s.id,
                    'name': s.name,
                    'pricing_type': s.pricing_type,
                    'base_price': str(s.base_price),
                    'price_max': str(s.price_max) if s.price_max is not None else None,
                    'duration_minutes': s.duration_minutes,
                    'fulfillment': s.fulfillment_kind,
                    'accepts_requests': s.allow_request,
                }
            )
    return {'services': services}


def get_business_summary(user, arguments):
    orgs = _business_orgs(user, arguments.get('organization_slug'))
    summaries = []
    for org in orgs:
        start, end, _ = _local_day_bounds(org)
        week_end = start + timedelta(days=7)
        summaries.append(
            {
                'business': org.name,
                'jobs_today': Booking.objects.filter(
                    organization=org,
                    start_at__gte=start,
                    start_at__lt=end,
                    status__in=OPEN_BOOKING_STATUSES,
                ).count(),
                'jobs_next_7_days': Booking.objects.filter(
                    organization=org,
                    start_at__gte=start,
                    start_at__lt=week_end,
                    status__in=OPEN_BOOKING_STATUSES,
                ).count(),
                'pending_booking_requests': Booking.objects.filter(
                    organization=org, status=Booking.Status.REQUESTED
                ).count(),
                'pending_service_inquiries': CustomerServiceInquiry.objects.filter(
                    organization=org,
                    status=CustomerServiceInquiry.Status.PENDING,
                    dismissed_at__isnull=True,
                ).count(),
                'active_services': Service.objects.filter(organization=org, is_active=True).count(),
            }
        )
    return {'businesses': summaries}


ORG_PROPERTY = {
    'organization_slug': {
        'type': 'string',
        'description': 'Optional. Limit results to one Luminexa business by its slug.',
    }
}

TOOLS = {
    'get_today_schedule': {
        'handler': get_today_schedule,
        'descriptor': {
            'name': 'get_today_schedule',
            'description': (
                "List today's confirmed Luminexa bookings with times, services, customer names, "
                'and job addresses. Use when the owner asks about today\'s jobs or schedule.'
            ),
            'inputSchema': {'type': 'object', 'properties': ORG_PROPERTY, 'additionalProperties': False},
            'annotations': {'readOnlyHint': True},
        },
    },
    'list_pending_requests': {
        'handler': list_pending_requests,
        'descriptor': {
            'name': 'list_pending_requests',
            'description': (
                'List booking requests and service inquiries waiting for the owner to reply or approve. '
                'Use when the owner asks about new or pending requests.'
            ),
            'inputSchema': {'type': 'object', 'properties': ORG_PROPERTY, 'additionalProperties': False},
            'annotations': {'readOnlyHint': True},
        },
    },
    'list_services': {
        'handler': list_services,
        'descriptor': {
            'name': 'list_services',
            'description': (
                'List the active services and prices published on Luminexa. '
                'Use when the owner asks what they offer or what they charge.'
            ),
            'inputSchema': {'type': 'object', 'properties': ORG_PROPERTY, 'additionalProperties': False},
            'annotations': {'readOnlyHint': True},
        },
    },
    'get_business_summary': {
        'handler': get_business_summary,
        'descriptor': {
            'name': 'get_business_summary',
            'description': (
                'Summarize jobs today and in the next 7 days, pending requests, and active services. '
                'Use for a quick overview of the business.'
            ),
            'inputSchema': {'type': 'object', 'properties': ORG_PROPERTY, 'additionalProperties': False},
            'annotations': {'readOnlyHint': True},
        },
    },
}
