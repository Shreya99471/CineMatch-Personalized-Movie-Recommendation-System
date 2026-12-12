"""Movie catalogue, search, filtering, details, CSV & TMDB import routes."""

import html
import textwrap
from flask import Blueprint, Response, current_app, jsonify, render_template, request

from database.db import db
from database.import_data import TMDBClient, import_movies_csv
from models.movie import Genre, Movie
from models.rating import Rating
from models.watchlist import Watchlist
from routes import get_current_user, get_recommender, login_required

movies_bp = Blueprint("movies", __name__)


def _query_movies(params: dict):
    q = (params.get("q") or "").strip()
    language = (params.get("language") or "").strip()
    genre = (params.get("genre") or "").strip()
    year = (params.get("year") or "").strip()
    sort = (params.get("sort") or "popularity").strip().lower()

    query = Movie.query
    if q:
        like_term = f"%{q}%"
        query = query.filter(
            db.or_(
                Movie.title.ilike(like_term),
                Movie.original_title.ilike(like_term),
            )
        )
    if language and language.lower() != "all":
        query = query.filter(db.func.lower(Movie.language) == language.lower())
    if genre and genre.lower() != "all":
        query = query.join(Movie.genres).filter(db.func.lower(Genre.name) == genre.lower())
    if year and year.isdigit():
        query = query.filter(Movie.release_year == int(year))

    if sort == "rating":
        query = query.order_by(
            Movie.average_rating.is_(None).asc(),
            Movie.average_rating.desc(),
            Movie.rating_count.desc(),
        )
    elif sort == "newest":
        query = query.order_by(
            Movie.release_year.is_(None).asc(),
            Movie.release_year.desc(),
            Movie.created_at.desc(),
        )
    elif sort == "title":
        query = query.order_by(Movie.title.asc())
    else:
        query = query.order_by(Movie.popularity.desc(), Movie.average_rating.desc())

    return query


@movies_bp.route("/explore")
def explore_page():
    user = get_current_user()
    page = max(1, request.args.get("page", 1, type=int))
    per_page = 24
    query = _query_movies(request.args)
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    watchlist_ids = set()
    if user:
        watchlist_ids = {
            w.movie_id for w in Watchlist.query.filter_by(user_id=user.user_id).all()
        }

    genres = [g.name for g in Genre.query.order_by(Genre.name.asc()).all()]
    years = [
        y[0]
        for y in db.session.query(Movie.release_year)
        .filter(Movie.release_year.isnot(None))
        .distinct()
        .order_by(Movie.release_year.desc())
        .limit(60)
        .all()
    ]

    return render_template(
        "explore.html",
        current_user=user,
        movies=[m.to_dict() for m in pagination.items],
        pagination=pagination,
        watchlist_ids=watchlist_ids,
        languages=current_app.config["SUPPORTED_LANGUAGES"],
        genres=genres,
        years=years,
        filters={
            "q": request.args.get("q", ""),
            "language": request.args.get("language", ""),
            "genre": request.args.get("genre", ""),
            "year": request.args.get("year", ""),
            "sort": request.args.get("sort", "popularity"),
        },
    )


@movies_bp.route("/movies/<int:movie_id>")
def movie_details_page(movie_id: int):
    movie = db.get_or_404(Movie, movie_id)
    user = get_current_user()

    user_rating = None
    in_watchlist = False
    if user:
        r = Rating.query.filter_by(user_id=user.user_id, movie_id=movie_id).first()
        user_rating = int(r.rating) if r else None
        in_watchlist = (
            Watchlist.query.filter_by(user_id=user.user_id, movie_id=movie_id).first()
            is not None
        )

    recommender = get_recommender()
    similar_movies = recommender.content_engine.get_similar_movies(movie_id, top_n=8)

    return render_template(
        "movie_details.html",
        current_user=user,
        movie=movie.to_dict(),
        user_rating=user_rating,
        in_watchlist=in_watchlist,
        similar_movies=similar_movies,
    )


# ---- JSON APIs ----

@movies_bp.route("/poster/<int:movie_id>.svg")
def movie_poster_svg(movie_id: int):
    """Render a clean, genre/language-styled SVG poster when no external poster_url is set."""
    movie = db.session.get(Movie, movie_id)
    if not movie:
        return Response("Not found", status=404)

    palettes = {
        "Kannada": ("#7f1d1d", "#f59e0b"),
        "Telugu": ("#7c2d12", "#fbbf24"),
        "Tamil": ("#581c87", "#e879f9"),
        "Hindi": ("#881337", "#fb7185"),
        "Malayalam": ("#064e3b", "#34d399"),
        "English": ("#1e3a8a", "#38bdf8"),
    }
    c1, c2 = palettes.get(movie.language, ("#1e293b", "#f5c518"))
    lines = textwrap.wrap(movie.title, width=16)[:3]
    title_tspans = "".join(
        f'<tspan x="200" dy="{0 if i == 0 else 36}">{html.escape(line)}</tspan>'
        for i, line in enumerate(lines)
    )
    year_str = str(movie.release_year) if movie.release_year else ""
    genres_str = html.escape(" · ".join(movie.genre_list[:2]) or "Cinema")
    lang_str = html.escape(movie.language.upper())

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 600" width="400" height="600">
  <defs>
    <linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{c1}"/>
      <stop offset="55%" stop-color="#0f172a"/>
      <stop offset="100%" stop-color="#090d16"/>
    </linearGradient>
  </defs>
  <rect width="400" height="600" fill="url(#g)"/>
  <circle cx="340" cy="90" r="110" fill="{c2}" fill-opacity="0.12"/>
  <circle cx="60" cy="510" r="130" fill="{c2}" fill-opacity="0.08"/>
  <rect x="22" y="22" width="356" height="556" rx="18" fill="none" stroke="rgba(255,255,255,0.14)" stroke-width="2"/>
  <rect x="42" y="48" width="128" height="30" rx="15" fill="{c2}" fill-opacity="0.2" stroke="{c2}" stroke-opacity="0.6"/>
  <text x="106" y="68" text-anchor="middle" fill="{c2}" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" letter-spacing="1.2">{lang_str}</text>
  <text x="200" y="270" text-anchor="middle" fill="#f8fafc" font-family="Segoe UI, Arial, sans-serif" font-size="30" font-weight="800">{title_tspans}</text>
  <rect x="135" y="405" width="130" height="3" rx="1.5" fill="{c2}"/>
  <text x="200" y="445" text-anchor="middle" fill="#cbd5e1" font-family="Segoe UI, Arial, sans-serif" font-size="16" font-weight="600">{genres_str}</text>
  <text x="200" y="480" text-anchor="middle" fill="{c2}" font-family="Segoe UI, Arial, sans-serif" font-size="18" font-weight="700">{html.escape(year_str)}</text>
  <text x="200" y="548" text-anchor="middle" fill="rgba(255,255,255,0.45)" font-family="Segoe UI, Arial, sans-serif" font-size="12" letter-spacing="2">CINEMATCH</text>
</svg>'''
    return Response(svg, mimetype="image/svg+xml")


@movies_bp.route("/api/movies", methods=["GET"])
def api_list_movies():
    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 24, type=int)))
    pagination = _query_movies(request.args).paginate(
        page=page, per_page=per_page, error_out=False
    )

    user = get_current_user()
    watchlist_ids = set()
    if user:
        watchlist_ids = {
            w.movie_id for w in Watchlist.query.filter_by(user_id=user.user_id).all()
        }

    items = []
    for m in pagination.items:
        d = m.to_dict()
        d["in_watchlist"] = m.movie_id in watchlist_ids
        items.append(d)

    return jsonify({
        "movies": items,
        "page": pagination.page,
        "per_page": pagination.per_page,
        "total": pagination.total,
        "pages": pagination.pages,
    }), 200


@movies_bp.route("/api/movies/<int:movie_id>", methods=["GET"])
def api_movie_detail(movie_id: int):
    movie = db.session.get(Movie, movie_id)
    if not movie:
        return jsonify({"error": "Movie not found."}), 404

    user = get_current_user()
    user_rating = None
    in_watchlist = False
    if user:
        r = Rating.query.filter_by(user_id=user.user_id, movie_id=movie_id).first()
        user_rating = int(r.rating) if r else None
        in_watchlist = (
            Watchlist.query.filter_by(user_id=user.user_id, movie_id=movie_id).first()
            is not None
        )

    recommender = get_recommender()
    similar = recommender.content_engine.get_similar_movies(movie_id, top_n=8)
    return jsonify({
        "movie": movie.to_dict(),
        "user_rating": user_rating,
        "in_watchlist": in_watchlist,
        "similar_movies": similar,
    }), 200


@movies_bp.route("/api/movies/<int:movie_id>/similar", methods=["GET"])
def api_similar_movies(movie_id: int):
    movie = db.session.get(Movie, movie_id)
    if not movie:
        return jsonify({"error": "Movie not found."}), 404

    top_n = min(30, max(1, request.args.get("limit", 10, type=int)))
    language = request.args.get("language") or None
    recommender = get_recommender()
    similar = recommender.content_engine.get_similar_movies(
        movie_id, top_n=top_n, language_filter=language
    )
    return jsonify({"movie_id": movie_id, "similar_movies": similar}), 200


@movies_bp.route("/api/genres", methods=["GET"])
def api_genres():
    genres = Genre.query.order_by(Genre.name.asc()).all()
    return jsonify({"genres": [g.to_dict() for g in genres]}), 200


@movies_bp.route("/api/languages", methods=["GET"])
def api_languages():
    counts = dict(
        db.session.query(Movie.language, db.func.count(Movie.movie_id))
        .group_by(Movie.language)
        .all()
    )
    supported = current_app.config["SUPPORTED_LANGUAGES"]
    return jsonify({
        "languages": [
            {"name": lang, "movie_count": counts.get(lang, 0)} for lang in supported
        ]
    }), 200


@movies_bp.route("/api/movies/import-csv", methods=["POST"])
@login_required
def api_import_csv():
    if "file" not in request.files:
        return jsonify({"error": "Please upload a CSV file under field 'file'."}), 400
    csv_file = request.files["file"]
    if not csv_file or not csv_file.filename:
        return jsonify({"error": "No CSV file selected."}), 400
    if not csv_file.filename.lower().endswith(".csv"):
        return jsonify({"error": "Only .csv files are supported."}), 400

    default_lang = request.form.get("default_language") or None
    try:
        summary = import_movies_csv(csv_file.stream, default_language=default_lang)
        get_recommender().invalidate_caches()
        return jsonify({"message": "CSV import completed.", "summary": summary}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"CSV import failed: {exc}"}), 500


@movies_bp.route("/api/tmdb/search", methods=["GET"])
@login_required
def api_tmdb_search():
    client = TMDBClient(current_app.config.get("TMDB_API_KEY", ""))
    if not client.is_configured:
        return jsonify({
            "error": "TMDB_API_KEY is not configured. Set TMDB_API_KEY in your .env file."
        }), 503

    query = (request.args.get("q") or "").strip()
    language = (request.args.get("language") or "").strip() or None
    try:
        if query:
            results = client.search_movies(query, language=language)
        elif language:
            results = client.discover_by_language(language)
        else:
            return jsonify({"error": "Provide 'q' search text or 'language' to discover."}), 400
        return jsonify({"results": results[:15]}), 200
    except Exception as exc:
        return jsonify({"error": f"TMDB request failed: {exc}"}), 502


@movies_bp.route("/api/movies/import-tmdb", methods=["POST"])
@login_required
def api_import_tmdb():
    client = TMDBClient(current_app.config.get("TMDB_API_KEY", ""))
    if not client.is_configured:
        return jsonify({
            "error": "TMDB_API_KEY is not configured. Add your free TMDB v3 API key in .env."
        }), 503

    payload = request.get_json(silent=True) or {}
    tmdb_ids = payload.get("tmdb_ids") or []
    if not isinstance(tmdb_ids, list) or not tmdb_ids:
        return jsonify({"error": "Provide a non-empty list of 'tmdb_ids'."}), 400

    try:
        summary = client.import_movies_by_ids([int(tid) for tid in tmdb_ids[:25]])
        get_recommender().invalidate_caches()
        return jsonify({"message": "TMDB import completed.", "summary": summary}), 200
    except Exception as exc:
        return jsonify({"error": f"TMDB import failed: {exc}"}), 502
