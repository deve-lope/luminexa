from django.conf import settings
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import include, path, re_path

from luminexa.media_views import serve_media
from muse_connector import registration as muse_registration
from muse_connector import views as muse_views


def api_root_redirect(request):
    """Port 9001 is the API only — send browsers to the React app."""
    return HttpResponseRedirect(settings.PUBLIC_APP_URL.rstrip('/') + '/login')


urlpatterns = [
    path('', api_root_redirect),
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls')),
    path('api/v1/', include('businesses.urls')),
    path('api/v1/', include('jobs.urls')),
    # Meta Muse connector: OAuth 2.1 token/revoke endpoints, discovery, MCP server.
    path('o/register/', muse_registration.MuseClientRegistrationView.as_view(), name='muse-register'),
    path('o/register/<str:client_id>/', muse_registration.management_not_available),
    path('o/', include('oauth2_provider.urls', namespace='oauth2_provider')),
    path(
        '.well-known/oauth-protected-resource',
        muse_views.protected_resource_metadata,
        name='muse-protected-resource',
    ),
    path(
        '.well-known/oauth-protected-resource/mcp/',
        muse_views.protected_resource_metadata,
        name='muse-protected-resource-mcp',
    ),
    path(
        '.well-known/oauth-authorization-server',
        muse_views.authorization_server_metadata,
        name='muse-authorization-server',
    ),
    path('mcp/', muse_views.MuseMcpAPIView.as_view(), name='muse-mcp'),
    path('api/v1/muse/oauth/consent/', muse_views.MuseConsentAPIView.as_view(), name='muse-consent'),
]

if settings.DEBUG or settings.SERVE_MEDIA:
    urlpatterns += [
        re_path(
            r'^media/(?P<path>.*)$',
            serve_media,
            {'document_root': settings.MEDIA_ROOT},
        ),
    ]
