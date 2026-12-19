import os
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env and .env.local if present
load_dotenv(BASE_DIR / '.env')
load_dotenv(BASE_DIR / '.env.local')

DJANGO_ENV = os.environ.get('DJANGO_ENV', 'production').strip().lower()
IS_LOCAL = (DJANGO_ENV == 'development')
_INSECURE_DEV_KEY = 'django-insecure-omnimatrix-dev-key-change-in-production-xyz'

DEBUG = os.environ.get('DEBUG', 'False').lower() in ('true', '1', 't')
SECRET_KEY = os.environ.get('SECRET_KEY', '').strip()
if not SECRET_KEY:
    if IS_LOCAL:
        SECRET_KEY = _INSECURE_DEV_KEY
    else:
        raise ImproperlyConfigured('SECRET_KEY must be set when DJANGO_ENV is not "development".')
elif not IS_LOCAL and SECRET_KEY == _INSECURE_DEV_KEY:
    raise ImproperlyConfigured('SECRET_KEY must not use the insecure default outside development.')

raw_hosts = os.environ.get('ALLOWED_HOSTS', '127.0.0.1,localhost' if IS_LOCAL else '')
ALLOWED_HOSTS = [h.strip() for h in raw_hosts.split(',') if h.strip()]
render_hostname = os.environ.get('RENDER_EXTERNAL_HOSTNAME')
if render_hostname and render_hostname not in ALLOWED_HOSTS and '*' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(render_hostname)

if not IS_LOCAL:
    if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS:
        raise ImproperlyConfigured(
            'ALLOWED_HOSTS must be explicitly set and must not contain "*" when DJANGO_ENV is not "development".'
        )

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sitemaps',
    # Third party
    'taggit',
    'import_export',
    'django_otp',
    'django_otp.plugins.otp_totp',
    'django_otp.plugins.otp_static',
    # Local apps
    'core',
    'projects',
    'ideas',
    'events',
    'memories',
    'community',
    'applications',
    'accounts',
    'queries',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django_otp.middleware.OTPMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'accounts.middleware.ForcePasswordChangeMiddleware',
]

ROOT_URLCONF = 'omnimatrix.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.global_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'omnimatrix.wsgi.application'

# Configurable Database: DATABASE_URL (Neon/Render), DB_* Postgres, or SQLite fallback
database_url = os.environ.get('DATABASE_URL', '').strip()
if database_url:
    parsed_db = urlparse(database_url)
    query_params = parse_qs(parsed_db.query)
    sslmode = query_params.get('sslmode', [None])[0]
    db_options = {}
    if sslmode:
        db_options['sslmode'] = sslmode
    elif parsed_db.hostname and 'neon.tech' in parsed_db.hostname:
        db_options['sslmode'] = 'require'

    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': unquote(parsed_db.path.lstrip('/')) or 'neondb',
            'USER': unquote(parsed_db.username or ''),
            'PASSWORD': unquote(parsed_db.password or ''),
            'HOST': parsed_db.hostname or 'localhost',
            'PORT': str(parsed_db.port or 5432),
            'CONN_MAX_AGE': 60,
            'OPTIONS': db_options,
        }
    }
else:
    db_engine = os.environ.get('DB_ENGINE', 'django.db.backends.sqlite3')
    if 'sqlite' in db_engine:
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': BASE_DIR / os.environ.get('DB_NAME', 'db.sqlite3'),
            }
        }
    else:
        DATABASES = {
            'default': {
                'ENGINE': db_engine,
                'NAME': os.environ.get('DB_NAME', 'omnimatrix'),
                'USER': os.environ.get('DB_USER', 'omnimatrix_user'),
                'PASSWORD': os.environ.get('DB_PASSWORD', ''),
                'HOST': os.environ.get('DB_HOST', 'localhost'),
                'PORT': os.environ.get('DB_PORT', '5432'),
            }
        }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'
WHITENOISE_MANIFEST_STRICT = os.environ.get('WHITENOISE_MANIFEST_STRICT', 'False').lower() in ('true', '1', 't')

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/'

# Email backend: console only when DEBUG=True, SMTP in production (env-configurable)
_default_email_backend = (
    'django.core.mail.backends.console.EmailBackend'
    if DEBUG
    else 'django.core.mail.backends.smtp.EmailBackend'
)
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', _default_email_backend)
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp-relay.brevo.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() in ('true', '1', 't')
EMAIL_USE_SSL = os.environ.get('EMAIL_USE_SSL', 'False').lower() in ('true', '1', 't')
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_TIMEOUT = int(os.environ.get('EMAIL_TIMEOUT', 15))
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'Omnimatrix <noreply@omnimatrix.club>')
QUERIES_NOTIFICATION_EMAIL = os.environ.get('QUERIES_NOTIFICATION_EMAIL', DEFAULT_FROM_EMAIL)
SITE_URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8008')

# Applicant email flags
APPLICANT_EMAILS_ENABLED = os.environ.get('APPLICANT_EMAILS_ENABLED', 'True').lower() in ('true', '1', 't')
SEND_REVIEWED_EMAIL = os.environ.get('SEND_REVIEWED_EMAIL', 'True').lower() in ('true', '1', 't')
EMAIL_SEND_IMMEDIATELY = os.environ.get('EMAIL_SEND_IMMEDIATELY', 'True').lower() in ('true', '1', 't')
EMAIL_REPLY_TO = os.environ.get('EMAIL_REPLY_TO', '')
EMAIL_MAX_ATTEMPTS = int(os.environ.get('EMAIL_MAX_ATTEMPTS', 3))
BREVO_WEBHOOK_SECRET = os.environ.get('BREVO_WEBHOOK_SECRET', '').strip()
DECISION_HOLD_REQUIRED = os.environ.get('DECISION_HOLD_REQUIRED', 'False').lower() in ('true', '1', 't')
APPLICATION_RETENTION_DAYS = int(os.environ.get('APPLICATION_RETENTION_DAYS', 365))
BACKUP_DIR = os.environ.get('BACKUP_DIR', os.path.join(BASE_DIR, 'backups'))
BACKUP_KEEP = int(os.environ.get('BACKUP_KEEP', 14))
REQUIRE_2FA_FOR_ADMINS = os.environ.get('REQUIRE_2FA_FOR_ADMINS', str(not DEBUG)).lower() in ('true', '1', 't')

# Onboarding defaults for accepted candidates
ONBOARDING_WHATSAPP_URL = os.environ.get('ONBOARDING_WHATSAPP_URL', 'https://chat.whatsapp.com/OmnimatrixCohort2027')
ONBOARDING_DISCORD_URL = os.environ.get('ONBOARDING_DISCORD_URL', 'https://discord.gg/omnimatrix')
ONBOARDING_ORIENTATION_DATE = os.environ.get('ONBOARDING_ORIENTATION_DATE', 'Saturday, Nov 28 • 5:00 PM IST')
ONBOARDING_CONTACT_EMAIL = os.environ.get('ONBOARDING_CONTACT_EMAIL', 'recruitment@omnimatrix.club')

# Session security
SESSION_COOKIE_AGE = 86400  # 1 day default, extended to 30 days if 'remember me' is checked
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'

# Login attempt & proxy settings
LOGIN_MAX_ATTEMPTS = int(os.environ.get('LOGIN_MAX_ATTEMPTS', 5))
LOGIN_LOCKOUT_MINUTES = int(os.environ.get('LOGIN_LOCKOUT_MINUTES', 15))
TRUSTED_PROXY_COUNT = int(os.environ.get('TRUSTED_PROXY_COUNT', '0' if DEBUG else '1'))

# Shared DatabaseCache so rate limits persist across workers and restarts
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': 'omnimatrix_cache_table',
    }
}

# Persistent Cloud Media Storage (S3-compatible), local disk fallback for dev
AWS_STORAGE_BUCKET_NAME = os.environ.get('AWS_STORAGE_BUCKET_NAME', '').strip()

if AWS_STORAGE_BUCKET_NAME:
    DEFAULT_FILE_STORAGE = 'storages.backends.s3boto3.S3Boto3Storage'
    AWS_ACCESS_KEY_ID = os.environ.get('AWS_ACCESS_KEY_ID', '')
    AWS_SECRET_ACCESS_KEY = os.environ.get('AWS_SECRET_ACCESS_KEY', '')
    AWS_S3_REGION_NAME = os.environ.get('AWS_S3_REGION_NAME', 'us-east-1')
    AWS_S3_ENDPOINT_URL = os.environ.get('AWS_S3_ENDPOINT_URL', None) or None
    AWS_QUERYSTRING_AUTH = False
    AWS_DEFAULT_ACL = None

# Production Security Settings
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'True').lower() in ('true', '1', 't')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_HTTPONLY = True
    SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
    raw_csrf = os.environ.get('CSRF_TRUSTED_ORIGINS', '').strip()
    CSRF_TRUSTED_ORIGINS = [o.strip() for o in raw_csrf.split(',') if o.strip()]
    if SITE_URL.startswith('https://') and SITE_URL.rstrip('/') not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(SITE_URL.rstrip('/'))
    if render_hostname:
        render_origin = f'https://{render_hostname}'
        if render_origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(render_origin)
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', 31536000))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    X_FRAME_OPTIONS = 'DENY'
