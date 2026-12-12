"""SQLAlchemy models package for CineMatch."""

from models.user import User
from models.movie import Movie, Genre, movie_genres
from models.rating import Rating
from models.watchlist import Watchlist
from models.preferences import UserPreference

__all__ = [
    "User",
    "Movie",
    "Genre",
    "movie_genres",
    "Rating",
    "Watchlist",
    "UserPreference",
]
