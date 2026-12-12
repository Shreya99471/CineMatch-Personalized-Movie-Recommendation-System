"""Shared route helpers and recommender accessors for CineMatch."""

from functools import wraps
from flask import current_app, g, jsonify, redirect, request, session, url_for
from models.user import User


def get_current_user() -> User | None:
    """Load the authenticated user for the current request session."""
    user_id = session.get("user_id")
    if not user_id:
        g._current_user = None
        g._current_user_uid = None
        return None
    if getattr(g, "_current_user_uid", None) == user_id and hasattr(g, "_current_user"):
        return g._current_user
    user = User.query.filter_by(user_id=user_id, is_dataset_user=False).first()
    if not user:
        session.pop("user_id", None)
        g._current_user = None
        g._current_user_uid = None
        return None
    g._current_user = user
    g._current_user_uid = user_id
    return user


def login_required(view_func):
    """Require an authenticated user for HTML pages or JSON API endpoints."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("auth.login_page", next=request.full_path))
        return view_func(*args, **kwargs)

    return wrapped


def get_recommender():
    """Return the app-level HybridRecommender instance."""
    return current_app.extensions["cinematch_recommender"]
