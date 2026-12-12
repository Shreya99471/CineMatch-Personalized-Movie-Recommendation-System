"""Watchlist model for user saved movies."""

from datetime import datetime, timezone
from database.db import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Watchlist(db.Model):
    __tablename__ = "watchlist"
    __table_args__ = (
        db.UniqueConstraint("user_id", "movie_id", name="uq_user_movie_watchlist"),
    )

    watchlist_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    movie_id = db.Column(
        db.Integer, db.ForeignKey("movies.movie_id", ondelete="CASCADE"), nullable=False, index=True
    )
    added_at = db.Column(db.DateTime, nullable=False, default=_utcnow)

    user = db.relationship("User", back_populates="watchlist_items")
    movie = db.relationship("Movie", back_populates="watchlist_entries")

    def to_dict(self, include_movie: bool = True) -> dict:
        data = {
            "watchlist_id": self.watchlist_id,
            "user_id": self.user_id,
            "movie_id": self.movie_id,
            "added_at": self.added_at.isoformat() if self.added_at else None,
        }
        if include_movie and self.movie:
            data["movie"] = self.movie.to_dict()
        return data
