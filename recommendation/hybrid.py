"""Hybrid recommendation engine combining Content-Based and Collaborative Filtering."""

from typing import Any, Optional

from models.movie import Movie
from models.preferences import UserPreference
from models.rating import Rating
from recommendation.collaborative import CollaborativeRecommender
from recommendation.content_based import ContentBasedRecommender


class HybridRecommender:
    """
    Combines Content-Based Filtering and Collaborative Filtering with configurable weights,
    user language/genre personalization, and transparent cold-start fallbacks.
    """

    def __init__(
        self,
        default_content_weight: float = 0.5,
        default_cf_weight: float = 0.5,
        min_ratings_for_cf: int = 3,
        cf_top_k_neighbors: int = 25,
    ):
        self.default_content_weight = default_content_weight
        self.default_cf_weight = default_cf_weight
        self.content_engine = ContentBasedRecommender()
        self.collab_engine = CollaborativeRecommender(
            min_ratings=min_ratings_for_cf,
            top_k_neighbors=cf_top_k_neighbors,
        )

    def invalidate_caches(self) -> None:
        self.content_engine.invalidate()
        self.collab_engine.invalidate()

    def recommend(
        self,
        user_id: int,
        top_n: int = 20,
        content_weight: Optional[float] = None,
        cf_weight: Optional[float] = None,
        language_filter: Optional[str] = None,
        genre_filter: Optional[str] = None,
        mode: str = "hybrid",
    ) -> dict[str, Any]:
        """
        Generate personalized recommendations for a user.

        mode: 'hybrid', 'content', or 'collaborative'
        """
        prefs = UserPreference.query.filter_by(user_id=user_id).first()
        preferred_languages = prefs.languages_list if prefs else ["English"]
        favorite_genres = prefs.genres_list if prefs else []

        w_c = (
            float(content_weight)
            if content_weight is not None
            else float(prefs.content_weight if prefs else self.default_content_weight)
        )
        w_cf = (
            float(cf_weight)
            if cf_weight is not None
            else float(prefs.collaborative_weight if prefs else self.default_cf_weight)
        )

        # Normalize weights safely
        w_c = max(0.0, w_c)
        w_cf = max(0.0, w_cf)
        total_w = w_c + w_cf
        if total_w <= 0:
            w_c, w_cf = 0.5, 0.5
        else:
            w_c, w_cf = w_c / total_w, w_cf / total_w

        user_ratings = Rating.query.filter_by(user_id=user_id).all()
        rated_movie_ids = {r.movie_id for r in user_ratings}
        rated_pairs = [(r.movie_id, int(r.rating)) for r in user_ratings]

        # 1. Content-Based Scores
        content_scores = self.content_engine.score_for_user(
            rated_movies=rated_pairs,
            favorite_genres=favorite_genres,
            preferred_languages=preferred_languages,
        )

        # 2. Collaborative Filtering Scores
        cf_result = self.collab_engine.recommend_for_user(user_id)
        cf_scores = cf_result["scores"] if cf_result["available"] else {}

        # 3. Candidate movies (exclude already rated movies)
        all_movies = Movie.query.all()
        max_pop = max((float(m.popularity or 0.0) for m in all_movies), default=1.0) or 1.0
        pref_langs_lower = {l.lower() for l in preferred_languages}
        fav_genres_lower = {g.lower() for g in favorite_genres}

        recommendations: list[dict[str, Any]] = []
        is_user_cold_start = not cf_result["available"]

        for movie in all_movies:
            if movie.movie_id in rated_movie_ids:
                continue

            if language_filter and movie.language.lower() != language_filter.lower():
                continue

            movie_genres_lower = {g.lower() for g in movie.genre_list}
            if genre_filter and genre_filter.lower() not in movie_genres_lower:
                continue

            c_score = float(content_scores.get(movie.movie_id, 0.0))
            cf_entry = cf_scores.get(movie.movie_id)
            has_cf_for_movie = cf_entry is not None

            if mode == "collaborative":
                if not has_cf_for_movie:
                    continue
                base_score = float(cf_entry["cf_score"])
                strategy = "collaborative"
                reason = (
                    f"Collaborative Filtering ({cf_entry['support']} similar users, "
                    f"pred {cf_entry['predicted_stars']}★)"
                )
            elif mode == "content":
                base_score = c_score
                strategy = "content"
                reason = "Content-Based Match (genres, description & language)"
            else:
                # Hybrid mode
                if not is_user_cold_start and has_cf_for_movie:
                    base_score = (w_c * c_score) + (w_cf * float(cf_entry["cf_score"]))
                    strategy = "hybrid"
                    reason = (
                        f"Hybrid ({int(round(w_c * 100))}% Content + "
                        f"{int(round(w_cf * 100))}% Collaborative)"
                    )
                elif not is_user_cold_start and not has_cf_for_movie:
                    # Item cold-start (e.g., Indian movie without rating history)
                    pop_norm = min(1.0, float(movie.popularity or 0.0) / max_pop)
                    base_score = (0.85 * c_score) + (0.15 * pop_norm)
                    strategy = "content_item_cold_start"
                    reason = "Content-Based Match (no rating history yet for collaborative filtering)"
                else:
                    # User cold-start: combine content preference alignment + popularity/rating quality
                    pop_norm = min(1.0, float(movie.popularity or 0.0) / max_pop)
                    rating_norm = (
                        (float(movie.average_rating) - 1.0) / 4.0
                        if movie.average_rating is not None
                        else 0.5 * pop_norm
                    )
                    base_score = (0.65 * c_score) + (0.20 * pop_norm) + (0.15 * rating_norm)
                    strategy = "cold_start"
                    reason = "Cold-Start: Language, Genre & Popularity Match"

            # Apply language & genre preference boost so preferred Indian/English films surface naturally
            lang_match = movie.language.lower() in pref_langs_lower
            genre_overlap = len(movie_genres_lower & fav_genres_lower)

            pref_boost = 0.0
            if lang_match:
                pref_boost += 0.12
            if genre_overlap > 0:
                pref_boost += min(0.10, 0.04 * genre_overlap)

            final_score = min(1.0, base_score + pref_boost)

            recommendations.append(
                {
                    "movie": movie.to_dict(),
                    "hybrid_score": round(final_score, 4),
                    "match_percent": round(final_score * 100, 1),
                    "content_score": round(c_score, 4),
                    "collaborative_score": round(float(cf_entry["cf_score"]), 4)
                    if has_cf_for_movie
                    else None,
                    "predicted_stars": cf_entry["predicted_stars"]
                    if has_cf_for_movie
                    else None,
                    "cf_available": has_cf_for_movie,
                    "strategy": strategy,
                    "reason": reason,
                    "matches_preferred_language": lang_match,
                }
            )

        recommendations.sort(key=lambda x: x["hybrid_score"], reverse=True)

        return {
            "items": recommendations[:top_n],
            "metadata": {
                "mode": mode,
                "content_weight": round(w_c, 2),
                "collaborative_weight": round(w_cf, 2),
                "cf_available_for_user": cf_result["available"],
                "cf_status_reason": cf_result["reason"],
                "user_rating_count": len(user_ratings),
                "neighbors_used": cf_result["neighbors_used"],
                "preferred_languages": preferred_languages,
                "favorite_genres": favorite_genres,
            },
        }
