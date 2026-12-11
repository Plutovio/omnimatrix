import os
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env and .env.local if present
load_dotenv(BASE_DIR / '.env')
load_dotenv(BASE_DIR / '.env.local')

SECRET_KEY = os.environ.get('SECRET_KEY', 'django-insecure-omnimatrix-dev-key-change-in-production-xyz')
DEBUG = os.environ.get('DEBUG', 'True').lower() in ('true', '1', 't')
raw_hosts = os.environ.get('ALLOWED_HOSTS', '*')
ALLOWED_HOSTS = [h.strip() for h in raw_hosts.split(',') if h.strip()]
render_hostname = os.environ.get('RENDER_EXTERNAL_HOSTNAME')
if render_hostname and render_hostname not in ALLOWED_HOSTS and '*' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(render_hostname)

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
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

# Email backend: console for dev, SMTP for production (Brevo-compatible)
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp-relay.brevo.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() in ('true', '1', 't')
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'Omnimatrix <noreply@omnimatrix.club>')
SITE_URL = os.environ.get('SITE_URL', 'http://127.0.0.1:8008')

# Applicant email flags
APPLICANT_EMAILS_ENABLED = os.environ.get('APPLICANT_EMAILS_ENABLED', 'True').lower() in ('true', '1', 't')
SEND_REVIEWED_EMAIL = os.environ.get('SEND_REVIEWED_EMAIL', 'True').lower() in ('true', '1', 't')
EMAIL_SEND_IMMEDIATELY = os.environ.get('EMAIL_SEND_IMMEDIATELY', 'True').lower() in ('true', '1', 't')
EMAIL_REPLY_TO = os.environ.get('EMAIL_REPLY_TO', '')
EMAIL_MAX_ATTEMPTS = int(os.environ.get('EMAIL_MAX_ATTEMPTS', 3))
BREVO_WEBHOOK_SECRET = os.environ.get('BREVO_WEBHOOK_SECRET', 'dev-webhook-secret-omnimatrix')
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

# Login attempt settings
LOGIN_MAX_ATTEMPTS = int(os.environ.get('LOGIN_MAX_ATTEMPTS', 5))
LOGIN_LOCKOUT_MINUTES = int(os.environ.get('LOGIN_LOCKOUT_MINUTES', 15))
USE_X_FORWARDED_FOR = os.environ.get('USE_X_FORWARDED_FOR', 'False').lower() in ('true', '1', 't')

# Production Security Settings
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = os.environ.get('SECURE_SSL_REDIRECT', 'True').lower() in ('true', '1', 't')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    if SITE_URL.startswith('https://'):
        CSRF_TRUSTED_ORIGINS = [SITE_URL.rstrip('/')]
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', 31536000))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    X_FRAME_OPTIONS = 'DENY'
