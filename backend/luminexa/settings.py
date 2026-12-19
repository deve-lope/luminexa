import sys
from pathlib import Path

from decouple import config

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = config('DJANGO_SECRET_KEY', default='')
if not SECRET_KEY:
    raise ValueError('DJANGO_SECRET_KEY environment variable is required')

DEBUG = config('DEBUG', default='True').lower() == 'true'
TESTING = len(sys.argv) > 1 and sys.argv[1] == 'test'
# Serve /media/ via Django (required when DEBUG=False, e.g. Docker prod-local).
# Non-public paths require auth; see luminexa.media_views.PUBLIC_MEDIA_PREFIXES.
SERVE_MEDIA = config('SERVE_MEDIA', default='True').lower() == 'true'

# SPA auth: HttpOnly cookie (JS cannot read). Prefer same-origin via frontend nginx.
AUTH_TOKEN_COOKIE_NAME = config('AUTH_TOKEN_COOKIE_NAME', default='lx_auth')
AUTH_TOKEN_COOKIE_MAX_AGE = config('AUTH_TOKEN_COOKIE_MAX_AGE', default=60 * 60 * 24 * 14, cast=int)
AUTH_TOKEN_COOKIE_SAMESITE = config('AUTH_TOKEN_COOKIE_SAMESITE', default='Lax')
AUTH_TOKEN_COOKIE_SECURE = config(
    'AUTH_TOKEN_COOKIE_SECURE',
    default='false' if DEBUG else 'true',
).lower() == 'true'
SESSION_COOKIE_SECURE = AUTH_TOKEN_COOKIE_SECURE
CSRF_COOKIE_SECURE = AUTH_TOKEN_COOKIE_SECURE
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

ALLOWED_HOSTS = [
    host.strip()
    for host in config('ALLOWED_HOSTS', default='localhost,127.0.0.1').split(',')
    if host.strip()
]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework.authtoken',
    'corsheaders',
    'accounts',
    'businesses',
    'jobs',
    'oauth2_provider',
    'muse_connector',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'luminexa.security.SecurityWatchMiddleware',
]

ROOT_URLCONF = 'luminexa.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'luminexa.wsgi.application'

_database_url = config('DATABASE_URL', default='')
if _database_url:
    import dj_database_url

    DATABASES = {
        'default': dj_database_url.config(
            default=_database_url,
            conn_max_age=600,
        ),
    }
else:
    _db_path = config('SQLITE_DB_PATH', default='')
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': Path(_db_path) if _db_path else BASE_DIR / 'db.sqlite3',
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_USER_MODEL = 'accounts.User'

# OAuth 2.1 server for the Meta Muse connector (authorization code + PKCE only).
OAUTH2_PROVIDER = {
    'PKCE_REQUIRED': True,
    'SCOPES': {
        'read': 'Read your Luminexa schedule, booking requests, and services',
    },
    'DEFAULT_SCOPES': ['read'],
    'ACCESS_TOKEN_EXPIRE_SECONDS': 60 * 60,
    'REFRESH_TOKEN_EXPIRE_SECONDS': 60 * 60 * 24 * 30,
    'ROTATE_REFRESH_TOKEN': True,
    'AUTHORIZATION_CODE_EXPIRE_SECONDS': 60 * 5,
    'ALLOWED_REDIRECT_URI_SCHEMES': ['https', 'http'] if DEBUG else ['https'],
    # Only muse_connector.registration.MuseClientRegistrationView is routed; the RFC 7592
    # update endpoint skips permission checks and would let a client change its redirect URI.
    'DCR_ENABLED': True,
    'DCR_REGISTRATION_PERMISSION_CLASSES': ('muse_connector.registration.MuseRegistrationPermission',),
}

# Dynamic client registration only accepts these redirect URIs (Meta Muse's OAuth callback).
MUSE_REDIRECT_URIS = config(
    'MUSE_REDIRECT_URIS',
    default='https://agent.meta.ai/api/hatch/oauth/callback',
).split()

REST_FRAMEWORK = {
    # Prefer HttpOnly cookie for the SPA; Authorization: Token still works for tests/API clients.
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'accounts.authentication.CookieTokenAuthentication',
        'rest_framework.authentication.TokenAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    # Baseline limits for every view without its own throttle_classes (bot scraping / enumeration).
    'DEFAULT_THROTTLE_CLASSES': [] if TESTING else [
        'luminexa.throttles.AnonBurstThrottle',
        'luminexa.throttles.AnonSustainedThrottle',
        'luminexa.throttles.UserBurstThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon_burst': config('THROTTLE_ANON_BURST', default='120/minute'),
        'anon_sustained': config('THROTTLE_ANON_SUSTAINED', default='5000/day'),
        'user_burst': config('THROTTLE_USER_BURST', default='600/minute'),
        'login': '20/minute',
        'register': '10/hour',
        'password_reset': '10/hour',
        'booking_create': '60/hour',
        'service_inquiry': '30/hour',
        'register_business': '5/hour',
        'map_search': '60/minute',
        'geocode': '30/minute',
        'business_type_write': '10/hour',
        'muse_consent': '20/hour',
        'muse_mcp': '60/minute',
        # Every Muse connect registers a client from Meta's shared egress IPs.
        'muse_register': config('THROTTLE_MUSE_REGISTER', default='120/hour'),
    },
    # Nginx overwrites X-Forwarded-For with the visitor IP (Cloudflare connecting IP).
    'NUM_PROXIES': 1,
}

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in config(
        'CORS_ALLOWED_ORIGINS',
        default='http://localhost:3000,http://127.0.0.1:3000',
    ).split(',')
    if origin.strip()
]
# Dev: allow phones on the local network (e.g. http://192.168.1.5:3000).
if DEBUG:
    CORS_ALLOWED_ORIGIN_REGEXES = [
        r'^http://192\.168\.\d{1,3}\.\d{1,3}(:\d+)?$',
        r'^http://10\.\d{1,3}\.\d{1,3}\.\d{1,3}(:\d+)?$',
        r'^http://172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}(:\d+)?$',
    ]
else:
    CORS_ALLOWED_ORIGIN_REGEXES = []
CORS_ALLOW_CREDENTIALS = True

_csrf_origins = config('CSRF_TRUSTED_ORIGINS', default='')
CSRF_TRUSTED_ORIGINS = [o.strip() for o in _csrf_origins.split(',') if o.strip()]

PUBLIC_APP_URL = config('PUBLIC_APP_URL', default='http://localhost:3000')

# Customers cannot book / reschedule into slots starting sooner than this.
CUSTOMER_BOOKING_LEAD_HOURS = config('CUSTOMER_BOOKING_LEAD_HOURS', default=2, cast=int)

DEFAULT_FROM_EMAIL = config('DEFAULT_FROM_EMAIL', default='noreply@luminexa.local')
EMAIL_BACKEND = config(
    'EMAIL_BACKEND',
    default='django.core.mail.backends.console.EmailBackend',
)
EMAIL_HOST = config('EMAIL_HOST', default='')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_HOST_USER = config('EMAIL_HOST_USER', default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default='True').lower() == 'true'

# Owner operational + security alerts (empty disables). Uses EMAIL_* above.
OWNER_ALERT_EMAIL = config('OWNER_ALERT_EMAIL', default='').strip()
SECURITY_FAILED_LOGIN_THRESHOLD = config('SECURITY_FAILED_LOGIN_THRESHOLD', default=8, cast=int)
SECURITY_FAILED_LOGIN_WINDOW = config('SECURITY_FAILED_LOGIN_WINDOW', default=600, cast=int)
SECURITY_AUTH_BURST_THRESHOLD = config('SECURITY_AUTH_BURST_THRESHOLD', default=12, cast=int)
SECURITY_AUTH_BURST_WINDOW = config('SECURITY_AUTH_BURST_WINDOW', default=300, cast=int)
SECURITY_SIGNUP_BURST_THRESHOLD = config('SECURITY_SIGNUP_BURST_THRESHOLD', default=4, cast=int)
SECURITY_SIGNUP_BURST_WINDOW = config('SECURITY_SIGNUP_BURST_WINDOW', default=1800, cast=int)
SECURITY_RATELIMIT_ALERT_THRESHOLD = config('SECURITY_RATELIMIT_ALERT_THRESHOLD', default=3, cast=int)
SECURITY_RATELIMIT_ALERT_WINDOW = config('SECURITY_RATELIMIT_ALERT_WINDOW', default=600, cast=int)
SECURITY_PROBE_THRESHOLD = config('SECURITY_PROBE_THRESHOLD', default=3, cast=int)
SECURITY_PROBE_WINDOW = config('SECURITY_PROBE_WINDOW', default=600, cast=int)
SECURITY_5XX_SPIKE_THRESHOLD = config('SECURITY_5XX_SPIKE_THRESHOLD', default=8, cast=int)
SECURITY_5XX_SPIKE_WINDOW = config('SECURITY_5XX_SPIKE_WINDOW', default=300, cast=int)

_cache_url = config('CACHE_URL', default='').strip()
if _cache_url:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': _cache_url,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'luminexa-default',
        }
    }

CELERY_BROKER_URL = config('CELERY_BROKER_URL', default='redis://localhost:6379/0')
CELERY_RESULT_BACKEND = config('CELERY_RESULT_BACKEND', default=CELERY_BROKER_URL)
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    'sync-recurring-slots-nightly': {
        'task': 'jobs.tasks.sync_all_recurring_slots',
        'schedule': 86400.0,
    },
    'booking-reminders-hourly': {
        'task': 'jobs.tasks.send_upcoming_booking_reminders',
        'schedule': 3600.0,
    },
}
