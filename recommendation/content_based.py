"""Content-based filtering recommendation engine using TF-IDF and Cosine Similarity."""

import re
from typing import Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from models.movie import Movie


def preprocess_text(text: str) -> str:
    """Clean and normalize text for TF-IDF vectorization."""
    if not text:
        return ""
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


class ContentBasedRecommender:
    """TF-IDF + Cosine Similarity content recommender over movie metadata."""

    def __init__(self):
        self._signature: Optional[tuple] = None
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._tfidf_matrix = None
        self._movie_ids: list[int] = []
        self._id_to_idx: dict[int, int] = {}
        self._movies_by_id: dict[int, Movie] = {}

    def _build_document(self, movie: Movie) -> str:
        genres = movie.genre_list
        # Repeat genres and language tokens to weight structured attributes meaningfully
        genres_tokens = " ".join([preprocess_text(g).replace(" ", "_") for g in genres] * 3)
        lang_token = f"lang_{preprocess_text(movie.language).replace(' ', '_')}"
        lang_tokens = f"{lang_token} {lang_token}"
        decade_token = (
            f"decade_{(movie.release_year // 10) * 10}s" if movie.release_year else ""
        )
        title_text = preprocess_text(movie.title)
        orig_title_text = preprocess_text(movie.original_title or "")
        desc_text = preprocess_text(movie.description or "")

        return " ".join(
            part
            for part in [
                genres_tokens,
                lang_tokens,
                decade_token,
                title_text,
                orig_title_text,
                desc_text,
            ]
            if part
        )

    def _ensure_index(self) -> None:
        movies = Movie.query.order_by(Movie.movie_id.asc()).all()
        signature = (
            len(movies),
            movies[-1].movie_id if movies else 0,
            sum(len(m.description or "") + len(m.genres_text or "") for m in movies),
        )
        if self._signature == signature and self._tfidf_matrix is not None:
            return

        self._movie_ids = [m.movie_id for m in movies]
        self._id_to_idx = {mid: idx for idx, mid in enumerate(self._movie_ids)}
        self._movies_by_id = {m.movie_id: m for m in movies}

        if not movies:
            self._tfidf_matrix = None
            self._vectorizer = None
            self._signature = signature
            return

        corpus = [self._build_document(m) or "movie" for m in movies]
        self._vectorizer = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            max_features=20000,
            token_pattern=r"(?u)\b[a-zA-Z0-9_]{2,}\b",
        )
        self._tfidf_matrix = self._vectorizer.fit_transform(corpus)
        self._signature = signature

    def invalidate(self) -> None:
        self._signature = None

    def get_similar_movies(
        self,
        movie_id: int,
        top_n: int = 10,
        language_filter: Optional[str] = None,
    ) -> list[dict]:
        """Return top-N movies most similar in metadata to the given movie_id."""
        self._ensure_index()
        if self._tfidf_matrix is None or movie_id not in self._id_to_idx:
            return []

        target_idx = self._id_to_idx[movie_id]
        sims = cosine_similarity(
            self._tfidf_matrix[target_idx], self._tfidf_matrix
        ).ravel()

        ranked_indices = np.argsort(sims)[::-1]
        results = []
        for idx in ranked_indices:
            cand_id = self._movie_ids[idx]
            if cand_id == movie_id:
                continue
            cand_movie = self._movies_by_id[cand_id]
            if language_filter and cand_movie.language.lower() != language_filter.lower():
                continue
            score = float(max(0.0, min(1.0, sims[idx])))
            results.append(
                {
                    "movie": cand_movie.to_dict(),
                    "similarity_score": round(score, 4),
                    "match_percent": round(score * 100, 1),
                }
            )
            if len(results) >= top_n:
                break
        return results

    def score_for_user(
        self,
        rated_movies: list[tuple[int, int]],
        favorite_genres: Optional[list[str]] = None,
        preferred_languages: Optional[list[str]] = None,
    ) -> dict[int, float]:
        """
        Compute normalized content-based scores [0.0, 1.0] for all catalogue movies.

        Combines the user's weighted rating profile in TF-IDF space with their
        explicit genre and language preferences.
        """
        self._ensure_index()
        if self._tfidf_matrix is None or self._vectorizer is None:
            return {}

        n_features = self._tfidf_matrix.shape[1]
        profile_vec = np.zeros((1, n_features), dtype=np.float64)
        has_signal = False

        # 1. Signal from rated movies
        for movie_id, rating_val in rated_movies:
            idx = self._id_to_idx.get(movie_id)
            if idx is None:
                continue
            # Positive weight for 3-5 stars, slight negative for 1-2 stars
            if rating_val >= 3:
                weight = (rating_val - 2.0) / 3.0  # 3->0.33, 4->0.67, 5->1.0
            else:
                weight = -0.25 * (3 - rating_val)
            profile_vec += weight * self._tfidf_matrix[idx].toarray()
            has_signal = True

        # 2. Signal from explicit genre and language preferences
        pref_tokens: list[str] = []
        for g in favorite_genres or []:
            tok = preprocess_text(g).replace(" ", "_")
            if tok:
                pref_tokens.extend([tok] * 3)
        for lang in preferred_languages or []:
            tok = f"lang_{preprocess_text(lang).replace(' ', '_')}"
            pref_tokens.extend([tok] * 2)

        if pref_tokens:
            pref_query = " ".join(pref_tokens)
            pref_vec = self._vectorizer.transform([pref_query]).toarray()
            # Stronger preference influence during cold-start; balanced when ratings exist
            pref_weight = 0.65 if rated_movies else 1.0
            profile_vec += pref_weight * pref_vec
            has_signal = True

        if not has_signal:
            return {mid: 0.0 for mid in self._movie_ids}

        norm = np.linalg.norm(profile_vec)
        if norm == 0:
            return {mid: 0.0 for mid in self._movie_ids}
        profile_vec /= norm

        sims = cosine_similarity(profile_vec, self._tfidf_matrix).ravel()
        sims = np.clip(sims, 0.0, 1.0)

        # Min-max stretch across positive similarities for clean score separation
        max_s = float(sims.max()) if len(sims) else 0.0
        if max_s > 0:
            sims = sims / max_s

        return {
            self._movie_ids[i]: round(float(sims[i]), 4)
            for i in range(len(self._movie_ids))
        }
