"""Database initialization and helper utilities for CineMatch."""

import os
from urllib.parse import urlparse
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

db = SQLAlchemy()


def ensure_mysql_database_exists(database_uri: str) -> tuple[bool, str]:
    """Create the target MySQL database if it does not already exist."""
    if not database_uri.startswith("mysql+pymysql://"):
        return True, "Non-MySQL database URI; skipping MySQL schema creation."

    try:
        import pymysql
        from urllib.parse import unquote

        parsed = urlparse(database_uri)
        db_name = parsed.path.lstrip("/")
        host = parsed.hostname or "localhost"
        port = parsed.port or 3306
        user = unquote(parsed.username or "root")
        password = unquote(parsed.password or "")

        conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            charset="utf8mb4",
            connect_timeout=5,
        )
        try:
            with conn.cursor() as cursor:
                cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                )
            conn.commit()
        finally:
            conn.close()
        return True, f"MySQL database '{db_name}' is ready."
    except Exception as exc:
        return False, f"Could not connect to MySQL server: {exc}"


def init_db(app) -> tuple[bool, str]:
    """Initialize SQLAlchemy tables and seed default genres."""
    db_uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if db_uri.startswith("sqlite:///"):
        db_dir = os.path.dirname(db_uri.replace("sqlite:///", "", 1))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
    elif db_uri.startswith("mysql+pymysql://"):
        ok, msg = ensure_mysql_database_exists(db_uri)
        if not ok:
            return False, msg

    try:
        with app.app_context():
            db.create_all()
            seed_default_genres(app.config.get("DEFAULT_GENRES", []))
            if not app.config.get("TESTING", False):
                seed_multilingual_catalogue(app.root_path)
        return True, "Database tables initialized successfully."
    except Exception as exc:
        return False, f"Database initialization error: {exc}"


def seed_multilingual_catalogue(root_path: str) -> int:
    """Seed multilingual movies (Kannada, Telugu, Tamil, Hindi, Malayalam, English) if catalogue is empty."""
    from models.movie import Movie
    from database.import_data import import_movies_csv

    if Movie.query.count() > 0:
        return 0
    seed_csv = os.path.join(root_path, "datasets", "multilingual_movies_seed.csv")
    if not os.path.isfile(seed_csv):
        return 0
    summary = import_movies_csv(seed_csv)
    return int(summary.get("inserted", 0))


def seed_default_genres(genre_names: list[str]) -> None:
    """Ensure baseline genres exist in the genres table."""
    from models.movie import Genre

    existing = {g.name.lower() for g in Genre.query.all()}
    added = False
    for name in genre_names:
        clean = name.strip()
        if clean and clean.lower() not in existing:
            db.session.add(Genre(name=clean))
            existing.add(clean.lower())
            added = True
    if added:
        db.session.commit()


def check_db_health() -> tuple[bool, str]:
    """Verify live database connectivity."""
    try:
        db.session.execute(text("SELECT 1"))
        return True, "Connected"
    except Exception as exc:
        return False, str(exc)
