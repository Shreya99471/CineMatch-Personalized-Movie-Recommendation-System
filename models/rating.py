"""Rating model for user movie ratings (1-5 stars)."""

from datetime import datetime, timezone
from database.db import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Rating(db.Model):
    __tablename__ = "ratings"
    __table_args__ = (
        db.UniqueConstraint("user_id", "movie_id", name="uq_user_movie_rating"),
        db.CheckConstraint("rating >= 1 AND rating <= 5", name="chk_ratings_range"),
    )

    rating_id = db.Column(db.BigInteger().with_variant(db.Integer, "sqlite"), primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    movie_id = db.Column(
        db.Integer, db.ForeignKey("movies.movie_id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating = db.Column(db.SmallInteger, nullable=False)
    rated_at = db.Column(db.DateTime, nullable=False, default=_utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=_utcnow, onupdate=_utcnow)
    source = db.Column(db.String(30), nullable=False, default="web")

    user = db.relationship("User", back_populates="ratings")
    movie = db.relationship("Movie", back_populates="ratings")

    def to_dict(self, include_movie: bool = False) -> dict:
        data = {
            "rating_id": self.rating_id,
            "user_id": self.user_id,
            "movie_id": self.movie_id,
            "rating": int(self.rating),
            "rated_at": self.rated_at.isoformat() if self.rated_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "source": self.source,
        }
        if include_movie and self.movie:
            data["movie"] = self.movie.to_dict()
        return data
