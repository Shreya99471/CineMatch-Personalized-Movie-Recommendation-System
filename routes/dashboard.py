"""Dashboard, analytics, user profile, preferences, and health routes."""

from collections import Counter, defaultdict
from flask import Blueprint, current_app, jsonify, render_template, request

from database.db import check_db_health, db
from models.movie import Genre, Movie
from models.preferences import UserPreference
from models.rating import Rating
from models.watchlist import Watchlist
from routes import get_current_user, get_recommender, login_required

dashboard_bp = Blueprint("dashboard", __name__)


def _compute_user_analytics(user_id: int) -> dict:
    total_movies = Movie.query.count()
    user_ratings = (
        Rating.query.filter_by(user_id=user_id)
        .order_by(Rating.updated_at.desc())
        .all()
    )
    watchlist_count = Watchlist.query.filter_by(user_id=user_id).count()
    prefs = UserPreference.query.filter_by(user_id=user_id).first()

    genre_counts: Counter = Counter()
    language_counts: Counter = Counter()
    monthly_counts: defaultdict = defaultdict(int)

    for r in user_ratings:
        if r.movie:
            language_counts[r.movie.language] += 1
            for g in r.movie.genre_list:
                genre_counts[g] += 1
        dt = r.updated_at or r.rated_at
        if dt:
            monthly_counts[dt.strftime("%Y-%m")] += 1

    # Also include preferred languages in language breakdown even before ratings exist
    pref_langs = prefs.languages_list if prefs else ["English"]
    fav_genres = prefs.genres_list if prefs else []

    sorted_months = sorted(monthly_counts.keys())[-12:]
    return {
        "total_movies": total_movies,
        "rated_count": len(user_ratings),
        "watchlist_count": watchlist_count,
        "preferred_languages": pref_langs,
        "favorite_genres": fav_genres,
        "recent_ratings": [r.to_dict(include_movie=True) for r in user_ratings[:6]],
        "charts": {
            "genre_distribution": {
                "labels": [k for k, _ in genre_counts.most_common(8)],
                "values": [v for _, v in genre_counts.most_common(8)],
            },
            "language_distribution": {
                "labels": list(language_counts.keys()) if language_counts else pref_langs,
                "values": list(language_counts.values())
                if language_counts
                else [0 for _ in pref_langs],
            },
            "monthly_activity": {
                "labels": sorted_months,
                "values": [monthly_counts[m] for m in sorted_months],
            },
        },
    }


@dashboard_bp.route("/dashboard")
@login_required
def dashboard_page():
    user = get_current_user()
    analytics = _compute_user_analytics(user.user_id)
    recommender = get_recommender()
    rec_result = recommender.recommend(user_id=user.user_id, top_n=8, mode="hybrid")

    trending_movies = (
        Movie.query.order_by(Movie.popularity.desc(), Movie.rating_count.desc())
        .limit(8)
        .all()
    )
    popular_movies = (
        Movie.query.filter(Movie.average_rating.isnot(None))
        .order_by(Movie.average_rating.desc(), Movie.rating_count.desc())
        .limit(8)
        .all()
    )
    recent_movies = Movie.query.order_by(Movie.created_at.desc()).limit(8).all()

    watchlist_ids = {
        w.movie_id for w in Watchlist.query.filter_by(user_id=user.user_id).all()
    }
    genres = [g.name for g in Genre.query.order_by(Genre.name.asc()).all()]

    return render_template(
        "dashboard.html",
        current_user=user,
        analytics=analytics,
        recommended=rec_result["items"],
        rec_meta=rec_result["metadata"],
        trending_movies=[m.to_dict() for m in trending_movies],
        popular_movies=[m.to_dict() for m in popular_movies],
        recent_movies=[m.to_dict() for m in recent_movies],
        watchlist_ids=watchlist_ids,
        languages=current_app.config["SUPPORTED_LANGUAGES"],
        genres=genres,
    )


@dashboard_bp.route("/profile")
@login_required
def profile_page():
    user = get_current_user()
    prefs = user.preferences
    if not prefs:
        prefs = UserPreference(user_id=user.user_id)
        db.session.add(prefs)
        db.session.commit()

    genres = [g.name for g in Genre.query.order_by(Genre.name.asc()).all()]
    analytics = _compute_user_analytics(user.user_id)
    tmdb_configured = bool(current_app.config.get("TMDB_API_KEY"))

    return render_template(
        "profile.html",
        current_user=user,
        preferences=prefs.to_dict(),
        languages=current_app.config["SUPPORTED_LANGUAGES"],
        genres=genres,
        analytics=analytics,
        tmdb_configured=tmdb_configured,
    )


# ---- JSON APIs ----

@dashboard_bp.route("/api/dashboard/analytics", methods=["GET"])
@login_required
def api_dashboard_analytics():
    user = get_current_user()
    return jsonify(_compute_user_analytics(user.user_id)), 200


@dashboard_bp.route("/api/preferences", methods=["GET"])
@login_required
def api_get_preferences():
    user = get_current_user()
    prefs = user.preferences
    if not prefs:
        prefs = UserPreference(user_id=user.user_id)
        db.session.add(prefs)
        db.session.commit()
    return jsonify({"preferences": prefs.to_dict()}), 200


@dashboard_bp.route("/api/preferences", methods=["PUT", "POST"])
@login_required
def api_update_preferences():
    user = get_current_user()
    payload = request.get_json(silent=True) or {}

    prefs = user.preferences
    if not prefs:
        prefs = UserPreference(user_id=user.user_id)
        db.session.add(prefs)

    if "preferred_languages" in payload:
        langs = payload["preferred_languages"]
        if isinstance(langs, str):
            langs = [x.strip() for x in langs.split(",") if x.strip()]
        if not isinstance(langs, list) or not langs:
            return jsonify({"error": "Select at least one preferred language."}), 400
        prefs.languages_list = langs

    if "favorite_genres" in payload:
        genres = payload["favorite_genres"]
        if isinstance(genres, str):
            genres = [x.strip() for x in genres.split(",") if x.strip()]
        if not isinstance(genres, list):
            return jsonify({"error": "favorite_genres must be a list."}), 400
        prefs.genres_list = genres

    if "content_weight" in payload and "collaborative_weight" in payload:
        try:
            cw = max(0.0, float(payload["content_weight"]))
            cfw = max(0.0, float(payload["collaborative_weight"]))
            total = cw + cfw
            if total <= 0:
                return jsonify({"error": "Weights must sum to a positive value."}), 400
            prefs.content_weight = round(cw / total, 2)
            prefs.collaborative_weight = round(cfw / total, 2)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid numeric weights."}), 400

    db.session.commit()
    return jsonify({
        "message": "Preferences updated successfully.",
        "preferences": prefs.to_dict(),
    }), 200


@dashboard_bp.route("/api/health", methods=["GET"])
def api_health():
    db_ok, db_msg = check_db_health()
    movie_count = Movie.query.count() if db_ok else 0
    rating_count = Rating.query.count() if db_ok else 0
    status_code = 200 if db_ok else 503
    return jsonify({
        "status": "healthy" if db_ok else "degraded",
        "database": {"connected": db_ok, "message": db_msg},
        "catalogue": {"movies": movie_count, "ratings": rating_count},
    }), status_code
