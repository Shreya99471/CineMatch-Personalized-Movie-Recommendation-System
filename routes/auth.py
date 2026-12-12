"""Authentication and landing page routes for CineMatch."""

import re
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for

from database.db import db
from models.movie import Genre, Movie
from models.preferences import UserPreference
from models.user import User
from routes import get_current_user, login_required

auth_bp = Blueprint("auth", __name__)

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9_.-]{3,40}$")


def _validate_registration(data: dict) -> list[str]:
    errors = []
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    confirm = data.get("confirm_password")

    if not USERNAME_REGEX.match(username):
        errors.append("Username must be 3-40 characters (letters, numbers, _, ., -).")
    if not EMAIL_REGEX.match(email):
        errors.append("Please provide a valid email address.")
    if len(password) < 6:
        errors.append("Password must be at least 6 characters long.")
    if confirm is not None and password != confirm:
        errors.append("Passwords do not match.")
    if User.query.filter(db.func.lower(User.username) == username.lower()).first():
        errors.append("That username is already taken.")
    if User.query.filter(db.func.lower(User.email) == email).first():
        errors.append("An account with that email already exists.")
    return errors


def _create_user_account(data: dict) -> User:
    username = data["username"].strip()
    email = data["email"].strip().lower()
    full_name = (data.get("full_name") or "").strip() or username

    user = User(
        username=username,
        email=email,
        full_name=full_name,
        is_dataset_user=False,
    )
    user.set_password(data["password"])
    db.session.add(user)
    db.session.flush()

    languages = data.get("preferred_languages") or ["English"]
    if isinstance(languages, str):
        languages = [x.strip() for x in languages.split(",") if x.strip()]
    genres = data.get("favorite_genres") or []
    if isinstance(genres, str):
        genres = [x.strip() for x in genres.split(",") if x.strip()]

    pref = UserPreference(
        user_id=user.user_id,
        content_weight=current_app.config.get("HYBRID_CONTENT_WEIGHT", 0.5),
        collaborative_weight=current_app.config.get("HYBRID_COLLABORATIVE_WEIGHT", 0.5),
    )
    pref.languages_list = languages
    pref.genres_list = genres
    db.session.add(pref)
    db.session.commit()
    return user


@auth_bp.route("/")
def landing_page():
    user = get_current_user()
    featured_movies = (
        Movie.query.order_by(Movie.popularity.desc(), Movie.average_rating.desc())
        .limit(8)
        .all()
    )
    total_movies = Movie.query.count()
    return render_template(
        "index.html",
        current_user=user,
        featured_movies=[m.to_dict() for m in featured_movies],
        total_movies=total_movies,
        supported_languages=current_app.config["SUPPORTED_LANGUAGES"],
    )


@auth_bp.route("/register", methods=["GET", "POST"])
def register_page():
    if get_current_user():
        return redirect(url_for("dashboard.dashboard_page"))

    genres = [g.name for g in Genre.query.order_by(Genre.name.asc()).all()]
    languages = current_app.config["SUPPORTED_LANGUAGES"]

    if request.method == "POST":
        form_data = {
            "username": request.form.get("username", ""),
            "email": request.form.get("email", ""),
            "full_name": request.form.get("full_name", ""),
            "password": request.form.get("password", ""),
            "confirm_password": request.form.get("confirm_password", ""),
            "preferred_languages": request.form.getlist("preferred_languages") or ["English"],
            "favorite_genres": request.form.getlist("favorite_genres"),
        }
        errors = _validate_registration(form_data)
        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template(
                "register.html",
                languages=languages,
                genres=genres,
                form_data=form_data,
            ), 400

        user = _create_user_account(form_data)
        session.clear()
        session["user_id"] = user.user_id
        session.permanent = True
        flash("Welcome to CineMatch! Your personalized account is ready.", "success")
        return redirect(url_for("dashboard.dashboard_page"))

    return render_template("register.html", languages=languages, genres=genres, form_data={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login_page():
    if get_current_user():
        return redirect(url_for("dashboard.dashboard_page"))

    if request.method == "POST":
        identifier = (request.form.get("identifier") or request.form.get("email") or "").strip()
        password = request.form.get("password") or ""

        if not identifier or not password:
            flash("Please enter your email/username and password.", "danger")
            return render_template("login.html", identifier=identifier), 400

        user = User.query.filter(
            User.is_dataset_user.is_(False),
            db.or_(
                db.func.lower(User.email) == identifier.lower(),
                db.func.lower(User.username) == identifier.lower(),
            ),
        ).first()

        if not user or not user.check_password(password):
            flash("Invalid credentials. Please check your email/username and password.", "danger")
            return render_template("login.html", identifier=identifier), 401

        session.clear()
        session["user_id"] = user.user_id
        session.permanent = True
        next_url = request.args.get("next")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(url_for("dashboard.dashboard_page"))

    return render_template("login.html", identifier="")


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout_page():
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("auth.landing_page"))


# ---- JSON APIs ----

@auth_bp.route("/api/auth/register", methods=["POST"])
def api_register():
    payload = request.get_json(silent=True) or {}
    errors = _validate_registration(payload)
    if errors:
        return jsonify({"errors": errors}), 400

    user = _create_user_account(payload)
    session.clear()
    session["user_id"] = user.user_id
    session.permanent = True
    return jsonify({"message": "Registration successful.", "user": user.to_dict()}), 201


@auth_bp.route("/api/auth/login", methods=["POST"])
def api_login():
    payload = request.get_json(silent=True) or {}
    identifier = (payload.get("identifier") or payload.get("email") or payload.get("username") or "").strip()
    password = payload.get("password") or ""

    if not identifier or not password:
        return jsonify({"error": "Identifier and password are required."}), 400

    user = User.query.filter(
        User.is_dataset_user.is_(False),
        db.or_(
            db.func.lower(User.email) == identifier.lower(),
            db.func.lower(User.username) == identifier.lower(),
        ),
    ).first()

    if not user or not user.check_password(password):
        return jsonify({"error": "Invalid credentials."}), 401

    session.clear()
    session["user_id"] = user.user_id
    session.permanent = True
    return jsonify({"message": "Login successful.", "user": user.to_dict()}), 200


@auth_bp.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"message": "Logged out."}), 200


@auth_bp.route("/api/auth/me", methods=["GET"])
@login_required
def api_me():
    user = get_current_user()
    return jsonify({
        "user": user.to_dict(),
        "preferences": user.preferences.to_dict() if user.preferences else None,
    }), 200
