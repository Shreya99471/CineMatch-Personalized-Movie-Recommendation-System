"""Application configuration for CineMatch."""

import os
from datetime import timedelta
from urllib.parse import quote_plus

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


BASE_DIR = os.path.abspath(os.path.dirname(__file__))

SUPPORTED_LANGUAGES = [
    "English",
    "Hindi",
    "Kannada",
    "Telugu",
    "Tamil",
    "Malayalam",
]

DEFAULT_GENRES = [
    "Action",
    "Adventure",
    "Animation",
    "Children's",
    "Comedy",
    "Crime",
    "Documentary",
    "Drama",
    "Fantasy",
    "Film-Noir",
    "Horror",
    "Musical",
    "Mystery",
    "Romance",
    "Sci-Fi",
    "Thriller",
    "War",
    "Western",
    "Family",
    "Biography",
    "History",
]


def _build_database_uri() -> str:
    """Build SQLAlchemy database URI from environment variables."""
    direct_url = os.getenv("DATABASE_URL", "").strip()
    if direct_url:
        return direct_url

    if os.getenv("USE_SQLITE_FALLBACK", "false").strip().lower() == "true":
        sqlite_path = os.path.join(BASE_DIR, "database", "cinematch_local.db")
        return f"sqlite:///{sqlite_path}"

    host = os.getenv("MYSQL_HOST", "localhost").strip()
    port = os.getenv("MYSQL_PORT", "3306").strip()
    user = quote_plus(os.getenv("MYSQL_USER", "root").strip())
    password = quote_plus(os.getenv("MYSQL_PASSWORD", "").strip())
    database = os.getenv("MYSQL_DATABASE", "cinematch_db").strip()

    auth = f"{user}:{password}" if password else user
    return f"mysql+pymysql://{auth}@{host}:{port}/{database}?charset=utf8mb4"


class Config:
    """Default production/development configuration."""

    SECRET_KEY = os.getenv("SECRET_KEY", "").strip() or "dev-cinematch-change-me-in-production"
    SQLALCHEMY_DATABASE_URI = _build_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 280,
    }

    PERMANENT_SESSION_LIFETIME = timedelta(days=7)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # Recommendation engine configuration
    HYBRID_CONTENT_WEIGHT = float(os.getenv("HYBRID_CONTENT_WEIGHT", "0.5"))
    HYBRID_COLLABORATIVE_WEIGHT = float(os.getenv("HYBRID_COLLABORATIVE_WEIGHT", "0.5"))
    MIN_RATINGS_FOR_CF = int(os.getenv("MIN_RATINGS_FOR_CF", "3"))
    CF_TOP_K_NEIGHBORS = int(os.getenv("CF_TOP_K_NEIGHBORS", "25"))

    # External metadata integration (optional)
    TMDB_API_KEY = os.getenv("TMDB_API_KEY", "").strip()
    TMDB_BASE_URL = "https://api.themoviedb.org/3"
    TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"

    SUPPORTED_LANGUAGES = SUPPORTED_LANGUAGES
    DEFAULT_GENRES = DEFAULT_GENRES
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB CSV upload limit


class TestingConfig(Config):
    """Configuration for automated testing."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False
