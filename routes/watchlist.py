"""User watchlist routes and APIs."""

from flask import Blueprint, jsonify, render_template, request
from sqlalchemy.exc import IntegrityError

from database.db import db
from models.movie import Movie
from models.watchlist import Watchlist
from routes import get_current_user, login_required

watchlist_bp = Blueprint("watchlist", __name__)


@watchlist_bp.route("/watchlist")
@login_required
def watchlist_page():
    user = get_current_user()
    items = (
        Watchlist.query.filter_by(user_id=user.user_id)
        .order_by(Watchlist.added_at.desc())
        .all()
    )
    return render_template(
        "watchlist.html",
        current_user=user,
        items=[item.to_dict(include_movie=True) for item in items],
    )


@watchlist_bp.route("/api/watchlist", methods=["GET"])
@login_required
def api_get_watchlist():
    user = get_current_user()
    items = (
        Watchlist.query.filter_by(user_id=user.user_id)
        .order_by(Watchlist.added_at.desc())
        .all()
    )
    return jsonify({
        "count": len(items),
        "items": [item.to_dict(include_movie=True) for item in items],
    }), 200


@watchlist_bp.route("/api/watchlist", methods=["POST"])
@login_required
def api_add_watchlist():
    user = get_current_user()
    payload = request.get_json(silent=True) or {}
    movie_id = payload.get("movie_id")
    if not movie_id:
        return jsonify({"error": "movie_id is required."}), 400

    movie = db.session.get(Movie, movie_id)
    if not movie:
        return jsonify({"error": "Movie not found."}), 404

    existing = Watchlist.query.filter_by(user_id=user.user_id, movie_id=movie_id).first()
    if existing:
        return jsonify({
            "message": "Movie is already in your watchlist.",
            "item": existing.to_dict(include_movie=True),
            "already_exists": True,
        }), 200

    entry = Watchlist(user_id=user.user_id, movie_id=movie_id)
    db.session.add(entry)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"message": "Movie is already in your watchlist."}), 200

    return jsonify({
        "message": "Added to watchlist.",
        "item": entry.to_dict(include_movie=True),
    }), 201


@watchlist_bp.route("/api/watchlist/toggle", methods=["POST"])
@login_required
def api_toggle_watchlist():
    user = get_current_user()
    payload = request.get_json(silent=True) or {}
    movie_id = payload.get("movie_id")
    if not movie_id:
        return jsonify({"error": "movie_id is required."}), 400

    movie = db.session.get(Movie, movie_id)
    if not movie:
        return jsonify({"error": "Movie not found."}), 404

    existing = Watchlist.query.filter_by(user_id=user.user_id, movie_id=movie_id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        return jsonify({"in_watchlist": False, "message": "Removed from watchlist."}), 200

    entry = Watchlist(user_id=user.user_id, movie_id=movie_id)
    db.session.add(entry)
    db.session.commit()
    return jsonify({"in_watchlist": True, "message": "Added to watchlist."}), 201


@watchlist_bp.route("/api/watchlist/<int:movie_id>", methods=["DELETE"])
@login_required
def api_remove_watchlist(movie_id: int):
    user = get_current_user()
    entry = Watchlist.query.filter_by(user_id=user.user_id, movie_id=movie_id).first()
    if not entry:
        return jsonify({"error": "Watchlist entry not found."}), 404

    db.session.delete(entry)
    db.session.commit()
    return jsonify({"message": "Removed from watchlist."}), 200
