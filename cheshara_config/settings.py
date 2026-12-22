from pathlib import Path
from datetime import timedelta
import os

from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent

from dotenv import load_dotenv
ENV_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ENV_BASE_DIR, ".env"))

SECRET_KEY = os.getenv("SECRET_KEY")
DEBUG = os.getenv("DEBUG", "False").strip().lower() in ("true", "1", "yes")
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "*").split(",")
CSRF_TRUSTED_ORIGINS = os.getenv("CSRF_TRUSTED_ORIGINS", "*").split(",")


# Application definition
INSTALLED_APPS = [
    'daphne',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'channels',
    
    # library app-----
    'rest_framework', 'rest_framework_simplejwt',
    'corsheaders', 'django_extensions', 'django_filters',
    'rest_framework_simplejwt.token_blacklist',
    'drf_spectacular',
    
    # custom app-----
    'accounts', 'ai', 'business', 'common', 'communications', 'core', 'crm', 'subscription', 'credits.apps.CreditsConfig', 'twilio_app', 'sentdm',
    'notifications.apps.NotificationsConfig', 'supports'
]


# ================================================================================
# ==================== Rest Frame Work Configurations Start====================
ENABLE_BROWSABLE_API = os.getenv('ENABLE_BROWSABLE_API', 'False') == 'True'
if ENABLE_BROWSABLE_API:
    DEFAULT_RENDERER_CLASSES_ = [
        'rest_framework.renderers.JSONRenderer',
        'rest_framework.renderers.BrowsableAPIRenderer',
    ]
else:
    DEFAULT_RENDERER_CLASSES_ = [
        'rest_framework.renderers.JSONRenderer'
    ]

REST_FRAMEWORK = {
    'DEFAULT_RENDERER_CLASSES': DEFAULT_RENDERER_CLASSES_,
    
    # 'EXCEPTION_HANDLER': 'core.exceptions.custom_exception_handler',
    
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    
    # 'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.LimitOffsetPagination',
    # 'PAGE_SIZE': 5,
    
    'DEFAULT_FILTER_BACKENDS': (
        'django_filters.rest_framework.DjangoFilterBackend',
    ),

    'DEFAULT_SCHEMA_CLASS': 'core.schema.TaggedAutoSchema',
}

SIMPLE_JWT = {
    'AUTH_HEADER_TYPES': ('Bearer',),
    'BLACKLIST_AFTER_ROTATION': True,
    'ROTATE_REFRESH_TOKENS': True,
    # 'ROTATE_REFRESH_TOKENS': False,
    
    'ACCESS_TOKEN_LIFETIME': timedelta(days=60),
    # 'ACCESS_TOKEN_LIFETIME': timedelta(minutes=5),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=60),
    
    "UPDATE_LAST_LOGIN": True,
}

CORS_ORIGIN_ALLOW_ALL = True

SPECTACULAR_SETTINGS = {
    'TITLE': 'Chesera API',
    'DESCRIPTION': 'API documentation for Chesera project',
    'VERSION': '1.0.0',
    'GENERIC_ADDITIONAL_PROPERTIES': None,
    'TAGS': [
        {'name': 'Auth - Admin', 'description': 'Admin authentication endpoints.'},
        {'name': 'Auth - User', 'description': 'Client OTP authentication endpoints.'},
        {'name': 'Auth - Shared', 'description': 'JWT refresh and verification endpoints.'},
        {'name': 'User Account', 'description': 'Current user profile and account management.'},
        {'name': 'User Plan Progress', 'description': 'Current user subscription and onboarding progress.'},
        {'name': 'Billing - User', 'description': 'Store catalog, subscription entitlement, credit wallet, usage, and estimates.'},
        {'name': 'Admin - Billing', 'description': 'Billing plans, store products, credit settings, and wallet administration.'},
        {'name': 'Business', 'description': 'Business management, automation and reply settings.'},
        {'name': 'Notifications', 'description': 'REST notifications for users and admin websocket-backed notifications.'},
        {'name': 'Sent.dm', 'description': 'Sent.dm sandbox, sender profile, message, and webhook endpoints.'},
        {'name': 'User Subscriptions', 'description': 'Apple/Google in-app subscription records and admin subscription review.'},
        {'name': 'Reference Data', 'description': 'Business type and industry reference data.'},
        {'name': 'API Schema', 'description': 'OpenAPI schema endpoint used by Swagger and ReDoc.'},
    ],    
    'SECURITY': [{'BearerAuth': []}],
    'COMPONENTS': {
        'SECURITY_SCHEMES': {
            'BearerAuth': {
                'type': 'http',
                'scheme': 'bearer',
                'bearerFormat': 'JWT',
            }
        }
    },
    # Add Swagger UI settings to sort tags alphabetically
    'SWAGGER_UI_SETTINGS': {
        'tagsSorter': 'alpha',      # Sorts tag groups alphabetically
        'operationsSorter': 'alpha',# (Optional) Sorts endpoints inside each tag alphabetically
    },
}

# ==================== Rest Frame Work Configurations End====================
# ================================================================================


MIDDLEWARE = [
    # library middleware
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
ROOT_URLCONF = 'cheshara_config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / "templates"],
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

WSGI_APPLICATION = 'cheshara_config.wsgi.application'
ASGI_APPLICATION = 'cheshara_config.asgi.application'


# Database
# https://docs.djangoproject.com/en/6.0/ref/settings/#databases

# Database
# Uses PostgreSQL in production (set DB_* env vars), SQLite for local dev.
if os.getenv('DB_NAME'):
    DATABASES = {
        'default': {
            'ENGINE': os.getenv('DB_ENGINE', 'django.db.backends.postgresql'),
            'NAME': os.getenv('DB_NAME'),
            'USER': os.getenv('DB_USER'),
            'PASSWORD': os.getenv('DB_PASSWORD'),
            'HOST': os.getenv('DB_HOST', 'localhost'),
            'PORT': os.getenv('DB_PORT', '5432'),
            'CONN_MAX_AGE': 60,
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }


# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]



# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True


# Static files (CSS, JavaScript, Images)
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"] if (BASE_DIR / "static").exists() else []

# Media / Storage
# Django 5.1+ configures file storage through STORAGES.  DEFAULT_FILE_STORAGE
# is intentionally not used here because Django 6 ignores that legacy setting.
# When USE_S3=True, all user-uploaded media is stored in AWS S3 via
# django-storages while static files continue to be served by WhiteNoise.
USE_S3 = os.getenv('USE_S3', 'False').strip().lower() in ('true', '1', 'yes')

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

if USE_S3:
    AWS_ACCESS_KEY_ID = os.getenv('AWS_ACCESS_KEY_ID')
    AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')
    AWS_STORAGE_BUCKET_NAME = os.getenv('AWS_STORAGE_BUCKET_NAME')
    AWS_S3_REGION_NAME = os.getenv('AWS_S3_REGION_NAME', 'us-east-1')
    AWS_S3_CUSTOM_DOMAIN = os.getenv('AWS_S3_CUSTOM_DOMAIN', f'{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com')
    STORAGES['default'] = {
        'BACKEND': 'storages.backends.s3.S3Storage',
        'OPTIONS': {
            'access_key': AWS_ACCESS_KEY_ID,
            'secret_key': AWS_SECRET_ACCESS_KEY,
            'bucket_name': AWS_STORAGE_BUCKET_NAME,
            'region_name': AWS_S3_REGION_NAME,
            'custom_domain': AWS_S3_CUSTOM_DOMAIN,
            'default_acl': None,
            'querystring_auth': False,
            'file_overwrite': False,
            'object_parameters': {'CacheControl': 'max-age=86400'},
        },
    }
    MEDIA_URL = f'https://{AWS_S3_CUSTOM_DOMAIN}/'
else:
    MEDIA_URL = '/media/'
    MEDIA_ROOT = os.getenv('MEDIA_ROOT', default=os.path.join(BASE_DIR, 'media'))

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'accounts.User'

# Upload Memory Size Settings
DATA_UPLOAD_MAX_MEMORY_SIZE = 200 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 200 * 1024 * 1024


FRONTEND_URL = os.getenv("FRONTEND_URL")



EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True').strip().lower() in ('true', '1', 'yes')
EMAIL_USE_SSL = os.getenv('EMAIL_USE_SSL', 'False').strip().lower() in ('true', '1', 'yes')
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'no-reply@remyza.com')


TWILIO_SMS_WEBHOOK_URL = "https://api.remyza.com/api/v1/twilio/webhook/"
TWILIO_VOICE_WEBHOOK_URL = "https://api.remyza.com/api/v1/twilio/voice/"


SENTDM_API_BASE = os.getenv("SENTDM_API_BASE", "https://api.sent.dm/v3")
SENTDM_API_KEY = os.getenv("SENTDM_API_KEY", "")
SENTDM_ORGANIZATION_ID = os.getenv("SENTDM_ORGANIZATION_ID", "")
SENTDM_SANDBOX_MODE = os.getenv("SENTDM_SANDBOX_MODE", "True").strip().lower() in ("true", "1", "yes")
# Sends signup OTPs for real even while SENTDM_SANDBOX_MODE keeps every other
# message in the sandbox.
SENTDM_OTP_LIVE_ENABLED = os.getenv("SENTDM_OTP_LIVE_ENABLED", "False").strip().lower() in ("true", "1", "yes")
SENTDM_SYSTEM_PROFILE_ID = os.getenv("SENTDM_SYSTEM_PROFILE_ID", "")
SENTDM_OTP_TEMPLATE_ID = os.getenv("SENTDM_OTP_TEMPLATE_ID", "")
SENTDM_OTP_TEMPLATE_NAME = os.getenv("SENTDM_OTP_TEMPLATE_NAME", "")
# Temporary operator-only OTP fallback while Sent.dm registration SMS and
# login-email delivery are being configured. Despite the legacy setting name,
# it controls both registration and client-login admin testing. Keep it False
# once both delivery channels are live.
REGISTRATION_OTP_ADMIN_FALLBACK_ENABLED = os.getenv(
    "REGISTRATION_OTP_ADMIN_FALLBACK_ENABLED", "False"
).strip().lower() in ("true", "1", "yes")
# App Store / Play review login. When both are set, a login-OTP request for
# exactly this email gets this fixed 6-digit code and no email is sent, so
# store reviewers can sign in. Leave both empty outside a store review.
APP_REVIEW_LOGIN_EMAIL = os.getenv("APP_REVIEW_LOGIN_EMAIL", "").strip().lower()
APP_REVIEW_LOGIN_OTP = os.getenv("APP_REVIEW_LOGIN_OTP", "").strip()
SENTDM_WEBHOOK_SECRET = os.getenv("SENTDM_WEBHOOK_SECRET", "")
# Each Sent webhook endpoint has its own signing secret. Keep the legacy
# setting as a fallback during the v1-to-v2 rollout so an existing deployment
# continues to verify requests until the endpoint-specific secrets are set.
SENTDM_INBOUND_WEBHOOK_SECRET = os.getenv(
    "SENTDM_INBOUND_WEBHOOK_SECRET", ""
)
SENTDM_INBOUND_WEBHOOK_LEGACY_SECRET = os.getenv(
    "SENTDM_INBOUND_WEBHOOK_LEGACY_SECRET", SENTDM_WEBHOOK_SECRET
)
SENTDM_PROFILE_WEBHOOK_SECRET = os.getenv(
    "SENTDM_PROFILE_WEBHOOK_SECRET", ""
)
SENTDM_PROFILE_WEBHOOK_LEGACY_SECRET = os.getenv(
    "SENTDM_PROFILE_WEBHOOK_LEGACY_SECRET", SENTDM_WEBHOOK_SECRET
)
SENTDM_WEBHOOK_TOLERANCE_SECONDS = int(os.getenv("SENTDM_WEBHOOK_TOLERANCE_SECONDS", "300"))
BILLING_HMAC_SECRET = os.getenv("BILLING_HMAC_SECRET", SECRET_KEY)
APPLE_IAP_BUNDLE_ID = os.getenv("APPLE_IAP_BUNDLE_ID", "com.chesera.app")
APPLE_IAP_APP_ID = os.getenv("APPLE_IAP_APP_ID", "")
APPLE_IAP_KEY_ID = os.getenv("APPLE_IAP_KEY_ID", "")
APPLE_IAP_ISSUER_ID = os.getenv("APPLE_IAP_ISSUER_ID", "")
APPLE_IAP_PRIVATE_KEY = os.getenv("APPLE_IAP_PRIVATE_KEY", "").replace("\\n", "\n")
APPLE_IAP_PRIVATE_KEY_PATH = os.getenv("APPLE_IAP_PRIVATE_KEY_PATH", "")
APPLE_ROOT_CA_PATHS = [
    value.strip() for value in os.getenv("APPLE_ROOT_CA_PATHS", "").split(",") if value.strip()
]
GOOGLE_PLAY_PACKAGE_NAME = os.getenv("GOOGLE_PLAY_PACKAGE_NAME", "com.chesera.app")
GOOGLE_PLAY_SERVICE_ACCOUNT_JSON = os.getenv("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "")
GOOGLE_PLAY_SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_PLAY_SERVICE_ACCOUNT_FILE", "")
GOOGLE_PUBSUB_AUDIENCE = os.getenv("GOOGLE_PUBSUB_AUDIENCE", "")
GOOGLE_PUBSUB_PUSH_SERVICE_ACCOUNT = os.getenv("GOOGLE_PUBSUB_PUSH_SERVICE_ACCOUNT", "")
OPENAI_REPLY_MODEL = os.getenv("OPENAI_REPLY_MODEL", "gpt-4o-mini")
OPENAI_SUMMARY_MODEL = os.getenv("OPENAI_SUMMARY_MODEL", "gpt-4o")
# Celery / background workers
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", CELERY_BROKER_URL)
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = os.getenv("CELERY_TASK_ALWAYS_EAGER", "False").strip().lower() in ("true", "1", "yes")
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BEAT_SCHEDULE = {
    "send-due-automated-follow-ups-every-minute": {
        "task": "sentdm.tasks.send_due_automated_follow_ups_task",
        "schedule": crontab(),
    },
    "expire-credit-buckets-every-10-minutes": {
        "task": "credits.tasks.expire_credit_buckets",
        "schedule": crontab(minute="*/10"),
    },
    "release-stale-credit-reservations-every-10-minutes": {
        "task": "credits.tasks.release_stale_reservations",
        "schedule": crontab(minute="*/10"),
    },
    "resume-paused-followups-every-10-minutes": {
        "task": "credits.tasks.resume_paused_followups",
        "schedule": crontab(minute="*/10"),
    },
}
SENTDM_WEBHOOK_ASYNC_ENABLED = os.getenv("SENTDM_WEBHOOK_ASYNC_ENABLED", "True").strip().lower() in ("true", "1", "yes")

# nginx is the only proxy and appends the real client IP last. Without this DRF
# keys throttles on the whole X-Forwarded-For header, which a client can vary.
REST_FRAMEWORK["NUM_PROXIES"] = 1
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {
    "client_signup": os.getenv("CLIENT_SIGNUP_THROTTLE_RATE", "5/hour"),
    "client_login_otp": os.getenv("CLIENT_LOGIN_OTP_THROTTLE_RATE", "5/hour"),
    "client_verify_otp": os.getenv("CLIENT_VERIFY_OTP_THROTTLE_RATE", "10/hour"),
    "admin_login": os.getenv("ADMIN_LOGIN_THROTTLE_RATE", "10/hour"),
      "password_reset": os.getenv("PASSWORD_RESET_THROTTLE_RATE", "5/hour"),
      "password_reset_verify": os.getenv("PASSWORD_RESET_VERIFY_THROTTLE_RATE", "10/hour"),
}

# Django logs only its own loggers at INFO. Include the accounts app so OTP
# deliveries can be traced by their Sent.dm message id.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"accounts": {"handlers": ["console"], "level": "INFO"}},
}

# Channels / WebSocket notifications
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [os.getenv("CHANNEL_REDIS_URL", CELERY_BROKER_URL)],
        },
    }
}


# CKEditor 5 Configuration
CKEDITOR_5_CONFIGS = {
    'default': {
        'toolbar': [
            'heading', '|',
            'bold', 'italic', 'link', 'bulletedList', 'numberedList', '|',
            'blockQuote', 'insertTable', '|',
            'undo', 'redo'
        ],
        'height': 300,
        'width': '100%',
    },
    'extends': {
        'blockToolbar': [
            'paragraph', 'heading1', 'heading2', 'heading3', '|',
            'bulletedList', 'numberedList', '|',
            'blockQuote',
        ],
        'toolbar': [
            'heading', '|',
            'outdent', 'indent', '|',
            'bold', 'italic', 'link', 'underline', 'strikethrough',
            'code', 'subscript', 'superscript', 'highlight', '|',
            'codeBlock', 'sourceEditing', 'insertImage',
            'bulletedList', 'numberedList', 'todoList', '|',
            'blockQuote', 'imageUpload', '|',
            'fontSize', 'fontFamily', 'fontColor', 'fontBackgroundColor',
            'mediaEmbed', 'removeFormat', 'insertTable',
        ],
        'image': {
            'toolbar': [
                'imageTextAlternative', '|',
                'imageStyle:alignLeft',
                'imageStyle:alignRight',
                'imageStyle:alignCenter',
                'imageStyle:side', '|'
            ],
            'styles': [
                'full',
                'side',
                'alignLeft',
                'alignRight',
                'alignCenter',
            ]
        },
        'table': {
            'contentToolbar': [
                'tableColumn', 'tableRow', 'mergeTableCells',
                'tableProperties', 'tableCellProperties'
            ],
            'tableProperties': {
                'borderColors': [],
                'backgroundColors': []
            },
            'tableCellProperties': {
                'borderColors': [],
                'backgroundColors': []
            }
        },
        'heading': {
            'options': [
                {'model': 'paragraph', 'title': 'Paragraph', 'class': 'ck-heading_paragraph'},
                {'model': 'heading1', 'view': 'h1', 'title': 'Heading 1', 'class': 'ck-heading_heading1'},
                {'model': 'heading2', 'view': 'h2', 'title': 'Heading 2', 'class': 'ck-heading_heading2'},
                {'model': 'heading3', 'view': 'h3', 'title': 'Heading 3', 'class': 'ck-heading_heading3'}
            ]
        }
    },
    'list': {
        'properties': {
            'styles': 'true',
            'startIndex': 'true',
            'reversed': 'true',
        }
    }
}

# CKEditor 5 file upload settings
CKEDITOR_5_UPLOAD_PATH = "uploads/"
CKEDITOR_5_FILE_STORAGE = "django.core.files.storage.FileSystemStorage"

