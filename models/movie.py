"""Movie, Genre, and MovieGenre models."""

from datetime import datetime, timezone
from database.db import db


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


movie_genres = db.Table(
    "movie_genres",
    db.Column(
        "movie_id",
        db.Integer,
        db.ForeignKey("movies.movie_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    db.Column(
        "genre_id",
        db.Integer,
        db.ForeignKey("genres.genre_id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
)


class Genre(db.Model):
    __tablename__ = "genres"

    genre_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(60), unique=True, nullable=False)

    movies = db.relationship(
        "Movie",
        secondary=movie_genres,
        back_populates="genres",
        lazy="dynamic",
    )

    def to_dict(self) -> dict:
        return {"genre_id": self.genre_id, "name": self.name}


class Movie(db.Model):
    __tablename__ = "movies"

    movie_id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    external_movielens_id = db.Column(db.Integer, unique=True, nullable=True)
    tmdb_id = db.Column(db.Integer, unique=True, nullable=True)

    title = db.Column(db.String(255), nullable=False, index=True)
    original_title = db.Column(db.String(255), nullable=True)
    release_year = db.Column(db.Integer, nullable=True, index=True)
    language = db.Column(db.String(50), nullable=False, default="English", index=True)
    genres_text = db.Column(db.String(255), nullable=True)
    description = db.Column(db.Text, nullable=True)
    poster_url = db.Column(db.String(500), nullable=True)

    average_rating = db.Column(db.Float, nullable=True, index=True)
    rating_count = db.Column(db.Integer, nullable=False, default=0)
    popularity = db.Column(db.Float, nullable=False, default=0.0, index=True)
    runtime = db.Column(db.Integer, nullable=True)
    metadata_source = db.Column(db.String(50), nullable=False, default="manual")
    created_at = db.Column(db.DateTime, nullable=False, default=_utcnow, index=True)

    # Relationships
    genres = db.relationship(
        "Genre",
        secondary=movie_genres,
        back_populates="movies",
        lazy="subquery",
    )
    ratings = db.relationship(
        "Rating", back_populates="movie", cascade="all, delete-orphan", lazy="dynamic"
    )
    watchlist_entries = db.relationship(
        "Watchlist", back_populates="movie", cascade="all, delete-orphan", lazy="dynamic"
    )

    @property
    def genre_list(self) -> list[str]:
        if self.genres:
            return [g.name for g in self.genres]
        if self.genres_text:
            return [g.strip() for g in self.genres_text.replace("|", ",").split(",") if g.strip()]
        return []

    def sync_genres(self, genre_names: list[str]) -> None:
        """Synchronize normalized genres relationship and genres_text column."""
        cleaned = []
        seen = set()
        for raw in genre_names:
            name = raw.strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                cleaned.append(name)

        genre_objs = []
        for name in cleaned:
            genre_obj = Genre.query.filter(db.func.lower(Genre.name) == name.lower()).first()
            if not genre_obj:
                genre_obj = Genre(name=name)
                db.session.add(genre_obj)
            genre_objs.append(genre_obj)

        self.genres = genre_objs
        self.genres_text = ", ".join(cleaned) if cleaned else None

    def to_dict(self) -> dict:
        genres = self.genre_list
        return {
            "movie_id": self.movie_id,
            "external_movielens_id": self.external_movielens_id,
            "tmdb_id": self.tmdb_id,
            "title": self.title,
            "original_title": self.original_title or self.title,
            "release_year": self.release_year,
            "language": self.language,
            "genres": genres,
            "genres_text": ", ".join(genres) if genres else (self.genres_text or ""),
            "description": self.description or "",
            "poster_url": self.poster_url or "",
            "average_rating": round(float(self.average_rating), 2)
            if self.average_rating is not None
            else None,
            "rating_count": self.rating_count or 0,
            "popularity": round(float(self.popularity or 0.0), 2),
            "runtime": self.runtime,
            "metadata_source": self.metadata_source,
        }
