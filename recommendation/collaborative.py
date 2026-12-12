"""Sparse user-based collaborative filtering engine designed for MovieLens 1M scale."""

from typing import Any, Optional

import numpy as np
from scipy.sparse import csr_matrix
from sklearn.metrics.pairwise import cosine_similarity

from database.db import db
from models.rating import Rating


class CollaborativeRecommender:
    """
    User-User Collaborative Filtering using mean-centered sparse rating vectors.

    Efficiently handles MovieLens 1M (1,000,209 ratings) using scipy.sparse CSR matrices
    and gracefully reports cold-start or unrated movies without fabricating scores.
    """

    def __init__(self, min_ratings: int = 3, top_k_neighbors: int = 25):
        self.min_ratings = min_ratings
        self.top_k_neighbors = top_k_neighbors
        self._signature: Optional[tuple] = None
        self._user_ids: list[int] = []
        self._movie_ids: list[int] = []
        self._uid_to_idx: dict[int, int] = {}
        self._mid_to_idx: dict[int, int] = {}
        self._rating_matrix: Optional[csr_matrix] = None
        self._centered_matrix: Optional[csr_matrix] = None
        self._user_means: Optional[np.ndarray] = None
        self._user_rating_counts: Optional[np.ndarray] = None

    def _ensure_matrix(self) -> None:
        stats = db.session.query(
            db.func.count(Rating.rating_id),
            db.func.max(Rating.rating_id),
            db.func.max(Rating.updated_at),
        ).first()
        signature = (int(stats[0] or 0), stats[1], str(stats[2]))

        if self._signature == signature and self._rating_matrix is not None:
            return

        rows = db.session.query(Rating.user_id, Rating.movie_id, Rating.rating).all()
        if not rows:
            self._signature = signature
            self._rating_matrix = None
            self._centered_matrix = None
            self._user_ids = []
            self._movie_ids = []
            self._uid_to_idx = {}
            self._mid_to_idx = {}
            return

        unique_users = sorted({int(r[0]) for r in rows})
        unique_movies = sorted({int(r[1]) for r in rows})
        self._user_ids = unique_users
        self._movie_ids = unique_movies
        self._uid_to_idx = {uid: i for i, uid in enumerate(unique_users)}
        self._mid_to_idx = {mid: j for j, mid in enumerate(unique_movies)}

        u_idx = np.fromiter((self._uid_to_idx[int(r[0])] for r in rows), dtype=np.int32)
        m_idx = np.fromiter((self._mid_to_idx[int(r[1])] for r in rows), dtype=np.int32)
        vals = np.fromiter((float(r[2]) for r in rows), dtype=np.float32)

        mat = csr_matrix(
            (vals, (u_idx, m_idx)),
            shape=(len(unique_users), len(unique_movies)),
            dtype=np.float32,
        )
        self._rating_matrix = mat

        # Compute per-user mean over rated entries only
        counts = np.diff(mat.indptr).astype(np.float32)
        sums = np.asarray(mat.sum(axis=1)).ravel().astype(np.float32)
        means = np.divide(sums, counts, out=np.zeros_like(sums), where=counts > 0)

        self._user_rating_counts = counts
        self._user_means = means

        # Mean-center non-zero entries while preserving sparsity
        centered = mat.copy()
        row_repeats = np.repeat(means, np.diff(centered.indptr))
        centered.data = centered.data - row_repeats
        # Avoid zero-norm vectors when a user gave identical ratings to everything
        zero_var_rows = np.asarray(centered.power(2).sum(axis=1)).ravel() == 0
        if np.any(zero_var_rows):
            # Fallback to raw offset around 3.0 for uniform raters so similarity remains defined
            uniform_indices = np.where(zero_var_rows)[0]
            for r_i in uniform_indices:
                start, end = centered.indptr[r_i], centered.indptr[r_i + 1]
                centered.data[start:end] = mat.data[start:end] - 3.0

        self._centered_matrix = centered
        self._signature = signature

    def invalidate(self) -> None:
        self._signature = None

    def recommend_for_user(self, user_id: int) -> dict[str, Any]:
        """
        Compute collaborative filtering predictions for unrated movies with rating support.

        Returns:
            {
                "available": bool,
                "reason": str,
                "user_rating_count": int,
                "neighbors_used": int,
                "scores": {movie_id: {"cf_score": float [0..1], "predicted_stars": float [1..5], "support": int}}
            }
        """
        self._ensure_matrix()
        if self._rating_matrix is None or self._centered_matrix is None:
            return {
                "available": False,
                "reason": "no_ratings_in_system",
                "user_rating_count": 0,
                "neighbors_used": 0,
                "scores": {},
            }

        u_idx = self._uid_to_idx.get(user_id)
        if u_idx is None:
            return {
                "available": False,
                "reason": "insufficient_user_history",
                "user_rating_count": 0,
                "neighbors_used": 0,
                "scores": {},
            }

        user_count = int(self._user_rating_counts[u_idx])
        if user_count < self.min_ratings:
            return {
                "available": False,
                "reason": "insufficient_user_history",
                "user_rating_count": user_count,
                "neighbors_used": 0,
                "scores": {},
            }

        target_vec = self._centered_matrix[u_idx]
        sims = cosine_similarity(target_vec, self._centered_matrix).ravel()
        sims[u_idx] = -1.0  # Exclude self

        pos_mask = sims > 0.0
        if not np.any(pos_mask):
            return {
                "available": False,
                "reason": "no_similar_users",
                "user_rating_count": user_count,
                "neighbors_used": 0,
                "scores": {},
            }

        pos_indices = np.where(pos_mask)[0]
        if len(pos_indices) > self.top_k_neighbors:
            top_local = np.argpartition(sims[pos_indices], -self.top_k_neighbors)[
                -self.top_k_neighbors :
            ]
            neighbor_indices = pos_indices[top_local]
        else:
            neighbor_indices = pos_indices

        neighbor_sims = sims[neighbor_indices]
        neighbor_centered = self._centered_matrix[neighbor_indices]  # (K, n_movies)
        neighbor_raw = self._rating_matrix[neighbor_indices]  # (K, n_movies)

        # Weighted sum of neighbor deviations per movie
        weighted_devs = neighbor_sims @ neighbor_centered  # shape: (n_movies,)
        # Binary mask of which neighbors actually rated each movie
        rated_indicator = (neighbor_raw > 0).astype(np.float32)
        sim_weight_sums = neighbor_sims @ rated_indicator
        support_counts = np.asarray(rated_indicator.sum(axis=0)).ravel().astype(int)

        # Exclude movies already rated by the target user
        already_rated_cols = set(self._rating_matrix[u_idx].indices.tolist())
        target_mean = float(self._user_means[u_idx])

        scores: dict[int, dict[str, Any]] = {}
        valid_cols = np.where((support_counts > 0) & (sim_weight_sums > 1e-8))[0]
        for col in valid_cols:
            if col in already_rated_cols:
                continue
            pred_star = target_mean + float(weighted_devs[col] / sim_weight_sums[col])
            pred_star = float(np.clip(pred_star, 1.0, 5.0))
            cf_norm = (pred_star - 1.0) / 4.0
            movie_id = self._movie_ids[col]
            scores[movie_id] = {
                "cf_score": round(cf_norm, 4),
                "predicted_stars": round(pred_star, 2),
                "support": int(support_counts[col]),
            }

        return {
            "available": bool(scores),
            "reason": "ok" if scores else "no_neighbor_overlap",
            "user_rating_count": user_count,
            "neighbors_used": int(len(neighbor_indices)),
            "scores": scores,
        }
