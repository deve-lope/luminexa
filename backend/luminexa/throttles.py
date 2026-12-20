from rest_framework.throttling import SimpleRateThrottle


class ClientIPRateThrottle(SimpleRateThrottle):
    """IP-based throttle using SimpleRateThrottle (ScopedRateThrottle is a no-op without view.throttle_scope)."""

    def get_cache_key(self, request, view):
        ident = self.get_ident(request)
        if ident is None:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': ident}


class AnonBurstThrottle(ClientIPRateThrottle):
    scope = 'anon_burst'

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            return None
        return super().get_cache_key(request, view)


class AnonSustainedThrottle(AnonBurstThrottle):
    scope = 'anon_sustained'


class UserBurstThrottle(ClientIPRateThrottle):
    scope = 'user_burst'

    def get_cache_key(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return None
        return self.cache_format % {'scope': self.scope, 'ident': f'user:{request.user.pk}'}


class LoginThrottle(ClientIPRateThrottle):
    scope = 'login'


class RegisterThrottle(ClientIPRateThrottle):
    scope = 'register'


class PasswordResetThrottle(ClientIPRateThrottle):
    scope = 'password_reset'


class BookingCreateThrottle(ClientIPRateThrottle):
    scope = 'booking_create'


class ServiceInquiryThrottle(ClientIPRateThrottle):
    scope = 'service_inquiry'


class RegisterBusinessThrottle(ClientIPRateThrottle):
    scope = 'register_business'


class MapSearchThrottle(ClientIPRateThrottle):
    scope = 'map_search'


class GeocodeThrottle(ClientIPRateThrottle):
    scope = 'geocode'


class BusinessTypeWriteThrottle(ClientIPRateThrottle):
    scope = 'business_type_write'


class MuseConsentThrottle(ClientIPRateThrottle):
    scope = 'muse_consent'


class MuseRegisterThrottle(ClientIPRateThrottle):
    scope = 'muse_register'


class MuseMcpThrottle(ClientIPRateThrottle):
    """Per-user throttle for /mcp/ so shared Meta cloud egress IPs don't throttle other providers."""

    scope = 'muse_mcp'

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = f'user:{request.user.pk}'
        else:
            ident = self.get_ident(request)
            if ident is None:
                return None
        return self.cache_format % {'scope': self.scope, 'ident': ident}
