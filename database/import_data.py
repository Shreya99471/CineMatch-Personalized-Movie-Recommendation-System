"""Dataset and metadata importers for CineMatch: MovieLens 1M, CSV, and optional TMDB API."""

import csv
import io
import os
import re
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd
import requests

from database.db import db
from models.movie import Genre, Movie
from models.rating import Rating
from models.user import User

LANGUAGE_CODE_MAP = {
    "English": "en",
    "Hindi": "hi",
    "Kannada": "kn",
    "Telugu": "te",
    "Tamil": "ta",
    "Malayalam": "ml",
}

REVERSE_LANGUAGE_CODE_MAP = {v: k for k, v in LANGUAGE_CODE_MAP.items()}

_YEAR_TITLE_PATTERN = re.compile(r"^(.*)\s+\((\d{4})\)\s*$")


def normalize_language(raw_lang: Optional[str], fallback: str = "English") -> str:
    """Normalize language name or ISO-639-1 code to canonical CineMatch language label."""
    if not raw_lang or not str(raw_lang).strip():
        return fallback
    val = str(raw_lang).strip()
    if val.lower() in REVERSE_LANGUAGE_CODE_MAP:
        return REVERSE_LANGUAGE_CODE_MAP[val.lower()]
    for supported in LANGUAGE_CODE_MAP:
        if val.lower() == supported.lower():
            return supported
    return val.title()


def _parse_movielens_title(raw_title: str) -> tuple[str, Optional[int]]:
    match = _YEAR_TITLE_PATTERN.match(raw_title.strip())
    if match:
        return match.group(1).strip(), int(match.group(2))
    return raw_title.strip(), None


def _parse_genres_field(raw_genres: Any) -> list[str]:
    if raw_genres is None or (isinstance(raw_genres, float) and pd.isna(raw_genres)):
        return []
    text = str(raw_genres).strip()
    if not text or text.lower() in {"(no genres listed)", "none", "nan"}:
        return []
    parts = [p.strip() for p in text.replace("|", ",").split(",")]
    return [p for p in parts if p]


def recompute_movie_rating_stats(movie_ids: Optional[list[int]] = None) -> int:
    """Recompute average_rating, rating_count, and popularity from actual Rating rows."""
    query = (
        db.session.query(
            Rating.movie_id,
            db.func.avg(Rating.rating).label("avg_r"),
            db.func.count(Rating.rating_id).label("cnt_r"),
        )
        .group_by(Rating.movie_id)
    )
    if movie_ids is not None:
        if not movie_ids:
            return 0
        query = query.filter(Rating.movie_id.in_(movie_ids))

    stats_by_movie = {row.movie_id: (float(row.avg_r), int(row.cnt_r)) for row in query.all()}

    target_movies = (
        Movie.query.filter(Movie.movie_id.in_(movie_ids)).all()
        if movie_ids is not None
        else Movie.query.all()
    )
    updated = 0
    for movie in target_movies:
        if movie.movie_id in stats_by_movie:
            avg_r, cnt_r = stats_by_movie[movie.movie_id]
            movie.average_rating = round(avg_r, 3)
            movie.rating_count = cnt_r
            # Popularity blends rating count & average rating if not externally set higher
            computed_pop = round(cnt_r * avg_r, 2)
            if movie.metadata_source == "movielens_1m" or movie.popularity == 0.0:
                movie.popularity = computed_pop
        else:
            if movie.rating_count != 0 or movie.average_rating is not None:
                movie.average_rating = None
                movie.rating_count = 0
        updated += 1

    db.session.commit()
    return updated


def import_movielens_1m(
    data_dir: str,
    batch_size: int = 5000,
    max_ratings: Optional[int] = None,
) -> dict[str, Any]:
    """
    Import MovieLens 1M dataset (movies.dat, users.dat, ratings.dat) into the database.

    MovieLens 1M primarily contains English-language films and ratings.
    Indian-language films should be imported via CSV or TMDB API without fabricating ratings.
    """
    movies_path = os.path.join(data_dir, "movies.dat")
    ratings_path = os.path.join(data_dir, "ratings.dat")
    users_path = os.path.join(data_dir, "users.dat")

    if not os.path.isfile(movies_path):
        raise FileNotFoundError(f"Missing MovieLens file: {movies_path}")
    if not os.path.isfile(ratings_path):
        raise FileNotFoundError(f"Missing MovieLens file: {ratings_path}")

    # 1. Load & cache genres
    genre_cache: dict[str, Genre] = {g.name.lower(): g for g in Genre.query.all()}

    def get_or_create_genre(name: str) -> Genre:
        key = name.lower()
        if key not in genre_cache:
            g = Genre(name=name)
            db.session.add(g)
            db.session.flush()
            genre_cache[key] = g
        return genre_cache[key]

    # 2. Import movies.dat
    existing_ml_movies = {
        m.external_movielens_id: m
        for m in Movie.query.filter(Movie.external_movielens_id.isnot(None)).all()
    }
    movies_inserted = 0
    movies_df = pd.read_csv(
        movies_path,
        sep="::",
        engine="python",
        names=["ml_movie_id", "raw_title", "raw_genres"],
        encoding="latin-1",
    )

    for row in movies_df.itertuples(index=False):
        ml_id = int(row.ml_movie_id)
        if ml_id in existing_ml_movies:
            continue
        title, year = _parse_movielens_title(str(row.raw_title))
        genres_list = _parse_genres_field(row.raw_genres)
        movie = Movie(
            external_movielens_id=ml_id,
            title=title,
            original_title=title,
            release_year=year,
            language="English",
            genres_text=", ".join(genres_list) if genres_list else None,
            description=None,
            poster_url=None,
            average_rating=None,
            rating_count=0,
            popularity=0.0,
            runtime=None,
            metadata_source="movielens_1m",
        )
        movie.genres = [get_or_create_genre(g) for g in genres_list]
        db.session.add(movie)
        movies_inserted += 1
        if movies_inserted % 500 == 0:
            db.session.flush()

    db.session.commit()

    ml_movie_to_db_id = {
        m.external_movielens_id: m.movie_id
        for m in Movie.query.filter(Movie.external_movielens_id.isnot(None)).all()
    }

    # 3. Import users.dat (if present) or infer unique users from ratings.dat
    existing_ml_users = {
        u.external_user_id: u.user_id
        for u in User.query.filter(User.external_user_id.isnot(None)).all()
    }
    users_inserted = 0

    if os.path.isfile(users_path):
        users_df = pd.read_csv(
            users_path,
            sep="::",
            engine="python",
            names=["ml_user_id", "gender", "age", "occupation", "zip_code"],
            encoding="latin-1",
        )
        user_rows = []
        for row in users_df.itertuples(index=False):
            ml_uid = int(row.ml_user_id)
            if ml_uid in existing_ml_users:
                continue
            user_rows.append(
                {
                    "username": f"ml_user_{ml_uid}",
                    "email": None,
                    "password_hash": "!movielens-dataset-user-no-login",
                    "full_name": f"MovieLens User {ml_uid}",
                    "is_dataset_user": True,
                    "external_user_id": ml_uid,
                    "gender": str(row.gender) if pd.notna(row.gender) else None,
                    "age_group": int(row.age) if pd.notna(row.age) else None,
                    "occupation": int(row.occupation) if pd.notna(row.occupation) else None,
                }
            )
        if user_rows:
            db.session.bulk_insert_mappings(User, user_rows)
            db.session.commit()
            users_inserted = len(user_rows)

    # 4. Read ratings.dat
    ratings_df = pd.read_csv(
        ratings_path,
        sep="::",
        engine="python",
        names=["ml_user_id", "ml_movie_id", "rating", "timestamp"],
        nrows=max_ratings,
        encoding="latin-1",
    )

    # Ensure any user present in ratings.dat (even if users.dat omitted) exists
    ml_user_to_db_id = {
        u.external_user_id: u.user_id
        for u in User.query.filter(User.external_user_id.isnot(None)).all()
    }
    missing_uids = [
        int(uid)
        for uid in ratings_df["ml_user_id"].unique()
        if int(uid) not in ml_user_to_db_id
    ]
    if missing_uids:
        extra_users = [
            {
                "username": f"ml_user_{uid}",
                "email": None,
                "password_hash": "!movielens-dataset-user-no-login",
                "full_name": f"MovieLens User {uid}",
                "is_dataset_user": True,
                "external_user_id": uid,
            }
            for uid in missing_uids
        ]
        db.session.bulk_insert_mappings(User, extra_users)
        db.session.commit()
        users_inserted += len(extra_users)
        ml_user_to_db_id = {
            u.external_user_id: u.user_id
            for u in User.query.filter(User.external_user_id.isnot(None)).all()
        }

    # Build existing rating pairs set to prevent duplicate key errors on re-import
    existing_pairs = set(
        db.session.query(Rating.user_id, Rating.movie_id)
        .filter(Rating.source == "movielens_1m")
        .all()
    )

    ratings_inserted = 0
    batch: list[dict[str, Any]] = []
    affected_movie_ids: set[int] = set()

    for row in ratings_df.itertuples(index=False):
        db_uid = ml_user_to_db_id.get(int(row.ml_user_id))
        db_mid = ml_movie_to_db_id.get(int(row.ml_movie_id))
        if not db_uid or not db_mid:
            continue
        pair = (db_uid, db_mid)
        if pair in existing_pairs:
            continue
        existing_pairs.add(pair)
        affected_movie_ids.add(db_mid)
        ts = datetime.fromtimestamp(int(row.timestamp), tz=timezone.utc).replace(tzinfo=None)
        batch.append(
            {
                "user_id": db_uid,
                "movie_id": db_mid,
                "rating": int(row.rating),
                "rated_at": ts,
                "updated_at": ts,
                "source": "movielens_1m",
            }
        )
        if len(batch) >= batch_size:
            db.session.bulk_insert_mappings(Rating, batch)
            db.session.commit()
            ratings_inserted += len(batch)
            batch.clear()

    if batch:
        db.session.bulk_insert_mappings(Rating, batch)
        db.session.commit()
        ratings_inserted += len(batch)

    if affected_movie_ids:
        recompute_movie_rating_stats(list(affected_movie_ids))

    return {
        "movies_inserted": movies_inserted,
        "users_inserted": users_inserted,
        "ratings_inserted": ratings_inserted,
        "affected_movies": len(affected_movie_ids),
    }


def _safe_int(val: Any) -> Optional[int]:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        if pd.isna(num):
            return None
        return int(num)
    except (ValueError, TypeError):
        return None


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        if pd.isna(num):
            return None
        return num
    except (ValueError, TypeError):
        return None


def import_movies_csv(
    source: Any,
    default_language: Optional[str] = None,
) -> dict[str, Any]:
    """
    Import movie metadata (e.g., Indian or international films) from a CSV file path or stream.

    Does NOT fabricate ratings: if `average_rating` is absent, it remains None.
    """
    if isinstance(source, (str, os.PathLike)):
        with open(source, "r", encoding="utf-8-sig", newline="") as f:
            content = f.read()
    elif hasattr(source, "read"):
        raw = source.read()
        content = raw.decode("utf-8-sig") if isinstance(raw, bytes) else str(raw)
    else:
        raise ValueError("Invalid CSV source; expected file path or readable stream.")

    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames:
        raise ValueError("CSV file is empty or missing headers.")

    headers_lower = {h.strip().lower(): h for h in reader.fieldnames if h}
    if "title" not in headers_lower:
        raise ValueError("CSV file must include a 'title' column.")

    inserted = 0
    skipped = 0
    errors: list[str] = []

    def get_col(row: dict, name: str) -> str:
        orig_key = headers_lower.get(name)
        return (row.get(orig_key) or "").strip() if orig_key else ""

    for idx, row in enumerate(reader, start=2):
        title = get_col(row, "title")
        if not title:
            errors.append(f"Row {idx}: missing title.")
            skipped += 1
            continue

        language = normalize_language(
            get_col(row, "language"), fallback=default_language or "English"
        )
        release_year = _safe_int(get_col(row, "release_year"))
        tmdb_id = _safe_int(get_col(row, "tmdb_id"))

        # Deduplicate by tmdb_id or (title, release_year, language)
        existing = None
        if tmdb_id is not None:
            existing = Movie.query.filter_by(tmdb_id=tmdb_id).first()
        if not existing:
            q = Movie.query.filter(
                db.func.lower(Movie.title) == title.lower(),
                db.func.lower(Movie.language) == language.lower(),
            )
            if release_year is not None:
                q = q.filter(Movie.release_year == release_year)
            existing = q.first()

        if existing:
            skipped += 1
            continue

        genres_list = _parse_genres_field(get_col(row, "genres"))
        popularity = _safe_float(get_col(row, "popularity"))
        avg_rating = _safe_float(get_col(row, "average_rating"))
        if avg_rating is not None and not (0.0 <= avg_rating <= 5.0):
            avg_rating = None

        movie = Movie(
            tmdb_id=tmdb_id,
            title=title,
            original_title=get_col(row, "original_title") or title,
            release_year=release_year,
            language=language,
            description=get_col(row, "description") or None,
            poster_url=get_col(row, "poster_url") or None,
            average_rating=avg_rating,
            rating_count=0,
            popularity=popularity if popularity is not None else 0.0,
            runtime=_safe_int(get_col(row, "runtime")),
            metadata_source="csv_import",
        )
        movie.sync_genres(genres_list)
        db.session.add(movie)
        inserted += 1

    db.session.commit()
    return {
        "inserted": inserted,
        "skipped": skipped,
        "errors": errors[:20],
    }


class TMDBClient:
    """Optional TMDB API v3 client for importing genuine movie metadata & posters."""

    def __init__(self, api_key: str, base_url: str = "https://api.themoviedb.org/3"):
        self.api_key = (api_key or "").strip()
        self.base_url = base_url.rstrip("/")
        self.image_base = "https://image.tmdb.org/t/p/w500"

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _get(self, path: str, params: Optional[dict] = None) -> dict[str, Any]:
        if not self.is_configured:
            raise RuntimeError(
                "TMDB_API_KEY is not configured. Add a free TMDB v3 API key to your .env file."
            )
        query_params = dict(params or {})
        query_params["api_key"] = self.api_key
        resp = requests.get(f"{self.base_url}{path}", params=query_params, timeout=12)
        resp.raise_for_status()
        return resp.json()

    def search_movies(self, query: str, language: Optional[str] = None, page: int = 1) -> list[dict]:
        params: dict[str, Any] = {"query": query, "page": page, "include_adult": False}
        data = self._get("/search/movie", params)
        results = data.get("results", [])
        if language:
            iso = LANGUAGE_CODE_MAP.get(normalize_language(language))
            if iso:
                results = [r for r in results if r.get("original_language") == iso] or results
        return results

    def discover_by_language(self, language: str, page: int = 1) -> list[dict]:
        iso = LANGUAGE_CODE_MAP.get(normalize_language(language), "en")
        data = self._get(
            "/discover/movie",
            {
                "with_original_language": iso,
                "sort_by": "popularity.desc",
                "page": page,
                "include_adult": False,
            },
        )
        return data.get("results", [])

    def get_movie_details(self, tmdb_id: int) -> dict[str, Any]:
        return self._get(f"/movie/{tmdb_id}")

    def import_movies_by_ids(self, tmdb_ids: list[int]) -> dict[str, Any]:
        inserted = 0
        skipped = 0
        for tid in tmdb_ids:
            if Movie.query.filter_by(tmdb_id=int(tid)).first():
                skipped += 1
                continue
            details = self.get_movie_details(int(tid))
            release_date = details.get("release_date") or ""
            year = int(release_date[:4]) if len(release_date) >= 4 and release_date[:4].isdigit() else None
            poster_path = details.get("poster_path")
            poster_url = f"{self.image_base}{poster_path}" if poster_path else None
            lang = normalize_language(details.get("original_language"), fallback="English")
            genres_list = [g["name"] for g in details.get("genres", []) if g.get("name")]

            movie = Movie(
                tmdb_id=int(details["id"]),
                title=details.get("title") or details.get("original_title") or f"TMDB {tid}",
                original_title=details.get("original_title"),
                release_year=year,
                language=lang,
                description=details.get("overview") or None,
                poster_url=poster_url,
                average_rating=None,  # Do not fabricate CineMatch ratings
                rating_count=0,
                popularity=float(details.get("popularity") or 0.0),
                runtime=details.get("runtime") or None,
                metadata_source="tmdb_api",
            )
            movie.sync_genres(genres_list)
            db.session.add(movie)
            inserted += 1

        db.session.commit()
        return {"inserted": inserted, "skipped": skipped}
