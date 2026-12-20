"""Authenticated media serving with a public whitelist for storefront assets."""

from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpResponseForbidden
from django.views.static import serve as django_serve
from rest_framework.exceptions import AuthenticationFailed

from accounts.authentication import CookieTokenAuthentication

# Intentionally public marketing / storefront assets (shown on public pages).
INLINE_MEDIA_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.gif'}

PUBLIC_MEDIA_PREFIXES = (
    'orgs/logos/',
    'orgs/banners/',
    'orgs/gallery/',
    'services/public/',
    'services/gallery/',
)


def _is_public_media_path(path: str) -> bool:
    normalized = (path or '').lstrip('/')
    if not normalized or '..' in Path(normalized).parts:
        return False
    return any(normalized.startswith(prefix) for prefix in PUBLIC_MEDIA_PREFIXES)


def _user_is_authenticated(request) -> bool:
    authenticators = (CookieTokenAuthentication(),)
    for authenticator in authenticators:
        try:
            result = authenticator.authenticate(request)
        except AuthenticationFailed:
            continue
        if result is not None:
            request.user = result[0]
            return True
    return bool(getattr(request.user, 'is_authenticated', False))


CHAT_ATTACHMENT_PREFIX = 'chat/attachments/'


def _can_read_chat_attachment(user, path: str) -> bool:
    """Chat files keep their original names, so access is limited to that conversation."""
    from jobs.message_services import (
        can_access_booking_messages,
        can_access_conversation,
        can_access_inquiry_messages,
    )
    from jobs.models import ServiceRequestMessage

    message = (
        ServiceRequestMessage.objects.filter(attachment=path)
        .select_related('conversation', 'booking', 'inquiry')
        .first()
    )
    if message is None:
        return False
    if message.conversation_id:
        return can_access_conversation(user, message.conversation)
    if message.booking_id:
        return can_access_booking_messages(user, message.booking)
    if message.inquiry_id:
        return can_access_inquiry_messages(user, message.inquiry)
    return False


def serve_media(request, path, document_root=None, show_indexes=False):
    """
    Serve media files. Public storefront prefixes are open; everything else
    requires a valid auth cookie or Token header.
    """
    document_root = document_root or settings.MEDIA_ROOT
    if not _is_public_media_path(path) and not _user_is_authenticated(request):
        return HttpResponseForbidden('Authentication required.')
    normalized = (path or '').lstrip('/')
    if normalized.startswith(CHAT_ATTACHMENT_PREFIX) and not _can_read_chat_attachment(
        request.user, normalized,
    ):
        raise Http404
    response = django_serve(
        request,
        path,
        document_root=document_root,
        show_indexes=False,
    )
    response['X-Content-Type-Options'] = 'nosniff'
    if Path(normalized).suffix.lower() not in INLINE_MEDIA_EXTENSIONS:
        response['Content-Disposition'] = 'attachment'
        response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response
