"""User ratings CRUD routes and APIs."""

from flask import Blueprint, jsonify, render_template, request

from database.db import db
from database.import_data import recompute_movie_rating_stats
from models.movie import Movie
from models.rating import Rating
from routes import get_current_user, get_recommender, login_required

ratings_bp = Blueprint("ratings", __name__)


@ratings_bp.route("/ratings")
@login_required
def ratings_page():
    user = get_current_user()
    user_ratings = (
        Rating.query.filter_by(user_id=user.user_id)
        .order_by(Rating.updated_at.desc())
        .all()
    )
    avg_given = (
        round(sum(r.rating for r in user_ratings) / len(user_ratings), 2)
        if user_ratings
        else 0.0
    )
    return render_template(
        "ratings.html",
        current_user=user,
        ratings=[r.to_dict(include_movie=True) for r in user_ratings],
        avg_given=avg_given,
    )


@ratings_bp.route("/api/ratings", methods=["GET"])
@login_required
def api_list_ratings():
    user = get_current_user()
    user_ratings = (
        Rating.query.filter_by(user_id=user.user_id)
        .order_by(Rating.updated_at.desc())
        .all()
    )
    return jsonify({
        "count": len(user_ratings),
        "ratings": [r.to_dict(include_movie=True) for r in user_ratings],
    }), 200


def _save_rating(user_id: int, movie_id: int, rating_val: int) -> tuple[dict, int]:
    if not isinstance(rating_val, int) or not (1 <= rating_val <= 5):
        return {"error": "Rating must be an integer between 1 and 5."}, 400

    movie = db.session.get(Movie, movie_id)
    if not movie:
        return {"error": "Movie not found."}, 404

    existing = Rating.query.filter_by(user_id=user_id, movie_id=movie_id).first()
    created = existing is None
    if existing:
        existing.rating = rating_val
        entry = existing
    else:
        entry = Rating(
            user_id=user_id,
            movie_id=movie_id,
            rating=rating_val,
            source="web",
        )
        db.session.add(entry)

    db.session.commit()
    recompute_movie_rating_stats([movie_id])
    get_recommender().invalidate_caches()
    db.session.refresh(movie)

    return {
        "message": "Rating saved." if created else "Rating updated.",
        "rating": entry.to_dict(include_movie=False),
        "movie_average_rating": movie.average_rating,
        "movie_rating_count": movie.rating_count,
    }, (201 if created else 200)


@ratings_bp.route("/api/ratings", methods=["POST"])
@login_required
def api_create_or_update_rating():
    user = get_current_user()
    payload = request.get_json(silent=True) or {}
    try:
        movie_id = int(payload.get("movie_id"))
        rating_val = int(payload.get("rating"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid integer movie_id and rating (1-5) are required."}), 400

    body, status = _save_rating(user.user_id, movie_id, rating_val)
    return jsonify(body), status


@ratings_bp.route("/api/ratings/<int:movie_id>", methods=["PUT"])
@login_required
def api_update_rating(movie_id: int):
    user = get_current_user()
    payload = request.get_json(silent=True) or {}
    try:
        rating_val = int(payload.get("rating"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid integer rating (1-5) is required."}), 400

    body, status = _save_rating(user.user_id, movie_id, rating_val)
    return jsonify(body), status


@ratings_bp.route("/api/ratings/<int:movie_id>", methods=["DELETE"])
@login_required
def api_delete_rating(movie_id: int):
    user = get_current_user()
    entry = Rating.query.filter_by(user_id=user.user_id, movie_id=movie_id).first()
    if not entry:
        return jsonify({"error": "Rating not found."}), 404

    db.session.delete(entry)
    db.session.commit()
    recompute_movie_rating_stats([movie_id])
    get_recommender().invalidate_caches()
    movie = db.session.get(Movie, movie_id)
    return jsonify({
        "message": "Rating deleted.",
        "movie_average_rating": movie.average_rating if movie else None,
        "movie_rating_count": movie.rating_count if movie else 0,
    }), 200
