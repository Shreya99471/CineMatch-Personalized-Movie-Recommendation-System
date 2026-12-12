"""UserPreference model for language, genre, and hybrid weight personalization."""

from datetime import datetime, timezone
from database.db import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class UserPreference(db.Model):
    __tablename__ = "user_preferences"

    preference_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    preferred_languages = db.Column(db.String(255), nullable=False, default="English")
    favorite_genres = db.Column(db.String(500), nullable=False, default="")
    content_weight = db.Column(db.Float, nullable=False, default=0.5)
    collaborative_weight = db.Column(db.Float, nullable=False, default=0.5)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)

    user = db.relationship("User", back_populates="preferences")

    @property
    def languages_list(self) -> list[str]:
        return [x.strip() for x in (self.preferred_languages or "").split(",") if x.strip()]

    @languages_list.setter
    def languages_list(self, languages: list[str]) -> None:
        cleaned = [x.strip() for x in languages if x and x.strip()]
        self.preferred_languages = ",".join(dict.fromkeys(cleaned)) or "English"

    @property
    def genres_list(self) -> list[str]:
        return [x.strip() for x in (self.favorite_genres or "").split(",") if x.strip()]

    @genres_list.setter
    def genres_list(self, genres: list[str]) -> None:
        cleaned = [x.strip() for x in genres if x and x.strip()]
        self.favorite_genres = ",".join(dict.fromkeys(cleaned))

    def to_dict(self) -> dict:
        return {
            "preference_id": self.preference_id,
            "user_id": self.user_id,
            "preferred_languages": self.languages_list,
            "favorite_genres": self.genres_list,
            "content_weight": round(float(self.content_weight), 2),
            "collaborative_weight": round(float(self.collaborative_weight), 2),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
