"""Personalized recommendation routes and APIs."""

from flask import Blueprint, current_app, jsonify, render_template, request

from models.movie import Genre
from models.watchlist import Watchlist
from routes import get_current_user, get_recommender, login_required

recommendations_bp = Blueprint("recommendations", __name__)


@recommendations_bp.route("/recommendations")
@login_required
def recommendations_page():
    user = get_current_user()
    recommender = get_recommender()

    mode = request.args.get("mode", "hybrid")
    if mode not in {"hybrid", "content", "collaborative"}:
        mode = "hybrid"

    language = request.args.get("language", "").strip() or None
    genre = request.args.get("genre", "").strip() or None
    c_w = request.args.get("content_weight", type=float)
    cf_w = request.args.get("cf_weight", type=float)

    result = recommender.recommend(
        user_id=user.user_id,
        top_n=24,
        content_weight=c_w,
        cf_weight=cf_w,
        language_filter=language,
        genre_filter=genre,
        mode=mode,
    )
    watchlist_ids = {
        w.movie_id for w in Watchlist.query.filter_by(user_id=user.user_id).all()
    }
    genres = [g.name for g in Genre.query.order_by(Genre.name.asc()).all()]

    return render_template(
        "recommendations.html",
        current_user=user,
        recommendations=result["items"],
        rec_meta=result["metadata"],
        watchlist_ids=watchlist_ids,
        languages=current_app.config["SUPPORTED_LANGUAGES"],
        genres=genres,
        selected_language=language or "",
        selected_genre=genre or "",
    )


@recommendations_bp.route("/api/recommendations", methods=["GET"])
@login_required
def api_recommendations():
    user = get_current_user()
    recommender = get_recommender()

    mode = request.args.get("mode", "hybrid")
    if mode not in {"hybrid", "content", "collaborative"}:
        return jsonify({"error": "Invalid mode. Choose hybrid, content, or collaborative."}), 400

    limit = min(50, max(1, request.args.get("limit", 20, type=int)))
    language = (request.args.get("language") or "").strip() or None
    genre = (request.args.get("genre") or "").strip() or None
    c_w = request.args.get("content_weight", type=float)
    cf_w = request.args.get("cf_weight", type=float)

    result = recommender.recommend(
        user_id=user.user_id,
        top_n=limit,
        content_weight=c_w,
        cf_weight=cf_w,
        language_filter=language,
        genre_filter=genre,
        mode=mode,
    )
    return jsonify(result), 200
