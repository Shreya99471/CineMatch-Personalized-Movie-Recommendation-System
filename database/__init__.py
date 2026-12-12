"""Database package for CineMatch."""

from database.db import db, init_db, check_db_health, seed_default_genres

__all__ = ["db", "init_db", "check_db_health", "seed_default_genres"]
