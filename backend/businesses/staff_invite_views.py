import uuid
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User

from .models import OrganizationMembership, StaffInvitation

STAFF_INVITE_TTL_DAYS = 14


class AcceptStaffInviteAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = (request.data.get('token') or '').strip()
        if not token:
            raise ValidationError({'token': 'Required.'})
        try:
            token = uuid.UUID(token)
        except ValueError:
            raise ValidationError({'detail': 'Invalid or expired invitation.'})
        invite = StaffInvitation.objects.filter(
            token=token,
            accepted_at__isnull=True,
            created_at__gte=timezone.now() - timedelta(days=STAFF_INVITE_TTL_DAYS),
        ).select_related('organization').first()
        if not invite:
            raise ValidationError({'detail': 'Invalid or expired invitation.'})
        if request.user.email.lower() != invite.email.lower():
            raise PermissionDenied('Sign in with the email address that received the invitation.')
        existing = OrganizationMembership.objects.filter(
            organization=invite.organization, user=request.user,
        ).first()
        if existing is None:
            OrganizationMembership.objects.create(
                organization=invite.organization,
                user=request.user,
                role=OrganizationMembership.Role.STAFF,
            )
        elif existing.role != OrganizationMembership.Role.OWNER:
            existing.role = OrganizationMembership.Role.STAFF
            existing.save(update_fields=['role'])
        invite.accepted_at = timezone.now()
        invite.save(update_fields=['accepted_at'])
        return Response({
            'detail': f'You joined {invite.organization.name} as staff.',
            'organization_slug': invite.organization.slug,
        })
