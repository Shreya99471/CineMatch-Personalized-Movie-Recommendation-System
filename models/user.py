"""User model for authentication and MovieLens dataset user profiles."""

from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash
from database.db import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=True)

    # Distinguishes CineMatch web users from MovieLens 1M imported user profiles
    is_dataset_user = db.Column(db.Boolean, nullable=False, default=False, index=True)
    external_user_id = db.Column(db.Integer, unique=True, nullable=True)
    gender = db.Column(db.String(10), nullable=True)
    age_group = db.Column(db.Integer, nullable=True)
    occupation = db.Column(db.Integer, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)

    # Relationships
    ratings = db.relationship(
        "Rating", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    watchlist_items = db.relationship(
        "Watchlist", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    preferences = db.relationship(
        "UserPreference",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def set_password(self, raw_password: str) -> None:
        """Hash and store password securely using Werkzeug PBKDF2/scrypt."""
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        """Verify password against stored hash (blocked for dataset-only accounts)."""
        if self.is_dataset_user:
            return False
        return check_password_hash(self.password_hash, raw_password)

    def to_dict(self) -> dict:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "email": self.email,
            "full_name": self.full_name,
            "is_dataset_user": self.is_dataset_user,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
