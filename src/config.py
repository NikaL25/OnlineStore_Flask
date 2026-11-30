import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / 'instance'

# Load environment variables from .env.local and .env if present
load_dotenv(BASE_DIR / '.env.local')
load_dotenv(BASE_DIR / '.env', override=True)


def _detect_pg_scheme() -> str:
    try:
        import psycopg2  # noqa: F401
        return 'postgresql+psycopg2://'
    except ImportError:
        try:
            import psycopg  # noqa: F401
            return 'postgresql+psycopg://'
        except ImportError:
            return 'postgresql+psycopg2://'


def normalize_database_url(raw_url: str | None) -> str | None:
    """
    Normalize PostgreSQL URLs (e.g. from Neon or Render) for SQLAlchemy 2.x.
    Converts 'postgres://', 'postgresql://', 'postgresql+psycopg://', or
    'postgresql+psycopg2://' to match the installed PostgreSQL driver.
    """
    if not raw_url:
        return None
    url = raw_url.strip()
    target_scheme = _detect_pg_scheme()
    for prefix in ('postgres://', 'postgresql://', 'postgresql+psycopg://', 'postgresql+psycopg2://'):
        if url.startswith(prefix):
            return target_scheme + url[len(prefix):]
    return url


class Config:
    """Base configuration shared across environments."""
    SECRET_KEY = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
        'pool_recycle': 300,
    }

    # Session & Cookie security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_HTTPONLY = True
    WTF_CSRF_ENABLED = True

    # File upload settings (16 MB max)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024
    MEDIA_FOLDER = str(BASE_DIR / 'media')

    # Cloudinary configuration
    CLOUDINARY_CLOUD_NAME = os.environ.get('CLOUDINARY_CLOUD_NAME', '')
    CLOUDINARY_API_KEY = os.environ.get('CLOUDINARY_API_KEY', '')
    CLOUDINARY_API_SECRET = os.environ.get('CLOUDINARY_API_SECRET', '')

    # IntaSend payment gateway configuration
    INTASEND_PUBLISHABLE_KEY = os.environ.get('INTASEND_PUBLISHABLE_KEY', '')
    INTASEND_API_TOKEN = os.environ.get('INTASEND_API_TOKEN', '')
    INTASEND_TEST_MODE = os.environ.get('INTASEND_TEST_MODE', 'true').lower() == 'true'
    INTASEND_PHONE_NUMBER = os.environ.get('INTASEND_PHONE_NUMBER', '254995551118')


class DevelopmentConfig(Config):
    """Development configuration."""
    DEBUG = True
    FLASK_ENV = 'development'
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_SECURE = False

    _db_url = normalize_database_url(os.environ.get('DATABASE_URL'))
    SQLALCHEMY_DATABASE_URI = _db_url or f"sqlite:///{INSTANCE_DIR / 'database.sqlite3'}"


class ProductionConfig(Config):
    """Production configuration for Render + Neon PostgreSQL."""
    DEBUG = False
    FLASK_ENV = 'production'
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True

    _db_url = normalize_database_url(os.environ.get('DATABASE_URL'))
    SQLALCHEMY_DATABASE_URI = _db_url or f"sqlite:///{INSTANCE_DIR / 'database.sqlite3'}"


config_by_name = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig,
}


def get_config():
    env = os.environ.get('FLASK_ENV', 'development').lower()
    return config_by_name.get(env, DevelopmentConfig)
