"""Comprehensive automated test suite for CineMatch."""

import io
import os
import tempfile
import pytest

from app import create_app
from config import TestingConfig
from database.db import db
from database.import_data import import_movielens_1m, import_movies_csv
from models.movie import Movie
from models.rating import Rating
from models.user import User


@pytest.fixture
def app():
    application = create_app(config_class=TestingConfig, initialize_database=True)
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _create_sample_movielens_dir(tmp_dir: str) -> str:
    """Create minimal valid MovieLens 1M .dat test fixtures in a temp folder."""
    movies_content = "\n".join([
        "1::Toy Story (1995)::Animation|Children's|Comedy",
        "2::Jumanji (1995)::Adventure|Children's|Fantasy",
        "3::Heat (1995)::Action|Crime|Thriller",
        "4::Blade Runner (1982)::Sci-Fi|Thriller",
        "5::The Matrix (1999)::Action|Sci-Fi|Thriller",
    ])
    users_content = "\n".join([
        "1::F::25::10::48067",
        "2::M::35::16::70072",
        "3::M::25::15::55117",
    ])
    ratings_content = "\n".join([
        "1::1::5::978300760",
        "1::2::4::978302109",
        "1::3::2::978301968",
        "2::1::5::978298413",
        "2::2::4::978298500",
        "2::4::5::978298600",
        "2::5::5::978298700",
        "3::3::5::978299000",
        "3::4::4::978299100",
        "3::5::5::978299200",
    ])

    with open(os.path.join(tmp_dir, "movies.dat"), "w", encoding="latin-1") as f:
        f.write(movies_content)
    with open(os.path.join(tmp_dir, "users.dat"), "w", encoding="latin-1") as f:
        f.write(users_content)
    with open(os.path.join(tmp_dir, "ratings.dat"), "w", encoding="latin-1") as f:
        f.write(ratings_content)
    return tmp_dir


def _register_and_login(client, username="testuser", email="test@example.com", password="password123"):
    resp = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password,
            "confirm_password": password,
            "preferred_languages": ["English", "Kannada", "Hindi"],
            "favorite_genres": ["Sci-Fi", "Thriller"],
        },
    )
    assert resp.status_code == 201
    return resp.get_json()["user"]


def test_health_and_pages(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["status"] == "healthy"
    assert data["database"]["connected"] is True

    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/explore").status_code == 200
    # Protected route redirects when logged out
    assert client.get("/dashboard").status_code == 302
    assert client.get("/api/recommendations").status_code == 401


def test_registration_login_and_password_security(app, client):
    user_data = _register_and_login(client, "arjun", "arjun@example.com", "secret123")

    with app.app_context():
        u = db.session.get(User, user_data["user_id"])
        assert u is not None
        assert u.password_hash != "secret123"
        assert u.check_password("secret123") is True
        assert u.check_password("wrong") is False

    # Logout and login again
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    login_bad = client.post("/api/auth/login", json={"identifier": "arjun", "password": "wrong"})
    assert login_bad.status_code == 401

    login_ok = client.post("/api/auth/login", json={"identifier": "arjun@example.com", "password": "secret123"})
    assert login_ok.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_movielens_and_csv_import_plus_search_and_filters(app, client):
    with app.app_context():
        with tempfile.TemporaryDirectory() as tmp:
            ml_dir = _create_sample_movielens_dir(tmp)
            ml_summary = import_movielens_1m(ml_dir)
            assert ml_summary["movies_inserted"] == 5
            assert ml_summary["users_inserted"] == 3
            assert ml_summary["ratings_inserted"] == 10

        # Import Indian-language movies via CSV without fabricating ratings
        csv_text = (
            "title,original_title,release_year,language,genres,description,runtime,popularity\n"
            "Kantara,ಕಾಂತಾರ,2022,Kannada,\"Action, Drama, Thriller\",Folklore coastal mystery drama,148,95.5\n"
            "3 Idiots,3 Idiots,2009,Hindi,\"Comedy, Drama\",Engineering college friendship story,170,92.0\n"
            "RRR,RRR,2022,Telugu,\"Action, Drama\",Historical revolutionary action epic,182,98.0\n"
            "Vikram,விக்ரம்,2022,Tamil,\"Action, Thriller\",Special agent investigates masked vigilantes,175,91.0\n"
            "Drishyam,ദൃശ്യം,2013,Malayalam,\"Crime, Drama, Thriller\",A father protects his family with an alibi,160,89.0\n"
        )
        csv_summary = import_movies_csv(io.StringIO(csv_text))
        assert csv_summary["inserted"] == 5

        kantara = Movie.query.filter_by(title="Kantara").first()
        assert kantara is not None
        assert kantara.language == "Kannada"
        assert kantara.average_rating is None  # Never fabricated!
        assert kantara.rating_count == 0

    # Search & filter API tests
    res = client.get("/api/movies?language=Kannada")
    assert res.status_code == 200
    assert res.get_json()["total"] == 1
    assert res.get_json()["movies"][0]["title"] == "Kantara"

    res_genre = client.get("/api/movies?genre=Sci-Fi&sort=rating")
    assert res_genre.status_code == 200
    assert res_genre.get_json()["total"] == 2

    res_search = client.get("/api/movies?q=Matrix")
    assert res_search.status_code == 200
    assert res_search.get_json()["movies"][0]["title"] == "The Matrix"

    res_year = client.get("/api/movies?year=2022")
    assert res_year.status_code == 200
    assert res_year.get_json()["total"] == 3


def test_ratings_watchlist_and_hybrid_recommendations(app, client):
    with app.app_context():
        with tempfile.TemporaryDirectory() as tmp:
            import_movielens_1m(_create_sample_movielens_dir(tmp))

        csv_text = (
            "title,release_year,language,genres,description,popularity\n"
            "Lucia,2013,Kannada,\"Drama, Sci-Fi, Thriller\",Psychological sci-fi thriller about lucid dreaming,85.0\n"
            "Andhadhun,2018,Hindi,\"Crime, Mystery, Thriller\",Blind pianist witnesses a murder,88.0\n"
        )
        import_movies_csv(io.StringIO(csv_text))

        toy_story = Movie.query.filter_by(title="Toy Story").first()
        jumanji = Movie.query.filter_by(title="Jumanji").first()
        heat = Movie.query.filter_by(title="Heat").first()
        lucia = Movie.query.filter_by(title="Lucia").first()
        ids = {
            "toy_story": toy_story.movie_id,
            "jumanji": jumanji.movie_id,
            "heat": heat.movie_id,
            "lucia": lucia.movie_id,
        }

    _register_and_login(client, "priya", "priya@example.com", "pass1234")

    # 1. Cold-start recommendation before any ratings
    cold_res = client.get("/api/recommendations")
    assert cold_res.status_code == 200
    cold_json = cold_res.get_json()
    assert cold_json["metadata"]["cf_available_for_user"] is False
    assert len(cold_json["items"]) > 0

    # 2. Watchlist add, duplicate check, toggle, delete
    wl_add = client.post("/api/watchlist", json={"movie_id": ids["lucia"]})
    assert wl_add.status_code == 201
    wl_dup = client.post("/api/watchlist", json={"movie_id": ids["lucia"]})
    assert wl_dup.status_code == 200
    assert wl_dup.get_json()["already_exists"] is True

    wl_list = client.get("/api/watchlist").get_json()
    assert wl_list["count"] == 1

    wl_del = client.delete(f"/api/watchlist/{ids['lucia']}")
    assert wl_del.status_code == 200
    assert client.get("/api/watchlist").get_json()["count"] == 0

    # 3. Rate 3 MovieLens movies to unlock Collaborative Filtering
    assert client.post("/api/ratings", json={"movie_id": ids["toy_story"], "rating": 5}).status_code == 201
    assert client.post("/api/ratings", json={"movie_id": ids["jumanji"], "rating": 4}).status_code == 201
    assert client.post("/api/ratings", json={"movie_id": ids["heat"], "rating": 2}).status_code == 201

    # Update rating validation & update
    assert client.post("/api/ratings", json={"movie_id": ids["heat"], "rating": 9}).status_code == 400
    assert client.put(f"/api/ratings/{ids['heat']}", json={"rating": 3}).status_code == 200

    # 4. Hybrid recommendations now have CF active for MovieLens movies,
    # while unrated Indian movie (Lucia) uses item cold-start (cf_available=False)
    hyb_res = client.get("/api/recommendations?content_weight=0.4&cf_weight=0.6")
    assert hyb_res.status_code == 200
    hyb_json = hyb_res.get_json()
    assert hyb_json["metadata"]["cf_available_for_user"] is True
    assert hyb_json["metadata"]["content_weight"] == 0.4
    assert hyb_json["metadata"]["collaborative_weight"] == 0.6

    by_title = {item["movie"]["title"]: item for item in hyb_json["items"]}
    assert "The Matrix" in by_title
    assert by_title["The Matrix"]["cf_available"] is True
    assert "Lucia" in by_title
    assert by_title["Lucia"]["cf_available"] is False  # Honest: no fabricated CF!

    # 5. Content-based similar movies endpoint
    sim_res = client.get(f"/api/movies/{ids['lucia']}/similar")
    assert sim_res.status_code == 200
    assert len(sim_res.get_json()["similar_movies"]) > 0

    # 6. Dashboard analytics & pages render cleanly when logged in
    analytics_res = client.get("/api/dashboard/analytics")
    assert analytics_res.status_code == 200
    analytics = analytics_res.get_json()
    assert analytics["rated_count"] == 3
    assert len(analytics["charts"]["genre_distribution"]["labels"]) > 0

    for page_url in ["/dashboard", "/recommendations", "/watchlist", "/ratings", "/profile", f"/movies/{ids['lucia']}"]:
        page_resp = client.get(page_url)
        assert page_resp.status_code == 200

    # 7. Delete rating
    del_rating = client.delete(f"/api/ratings/{ids['heat']}")
    assert del_rating.status_code == 200
    assert client.get("/api/ratings").get_json()["count"] == 2


def test_preferences_csv_upload_and_error_handling(client):
    _register_and_login(client, "kiran", "kiran@example.com", "pass1234")

    # Update preferences
    pref_res = client.put(
        "/api/preferences",
        json={
            "preferred_languages": ["Kannada", "Malayalam", "English"],
            "favorite_genres": ["Thriller", "Drama"],
            "content_weight": 0.7,
            "collaborative_weight": 0.3,
        },
    )
    assert pref_res.status_code == 200
    prefs = pref_res.get_json()["preferences"]
    assert "Kannada" in prefs["preferred_languages"]
    assert prefs["content_weight"] == 0.7

    # Upload CSV via multipart endpoint
    csv_bytes = io.BytesIO(
        b"title,release_year,language,genres,description\n"
        b"Ulidavaru Kandanthe,2014,Kannada,\"Crime, Drama\",Coastal anthology thriller\n"
    )
    upload_res = client.post(
        "/api/movies/import-csv",
        data={"file": (csv_bytes, "kannada_movies.csv")},
        content_type="multipart/form-data",
    )
    assert upload_res.status_code == 200
    assert upload_res.get_json()["summary"]["inserted"] == 1

    # Graceful 503 when TMDB_API_KEY is not configured
    tmdb_res = client.get("/api/tmdb/search?q=Kantara")
    assert tmdb_res.status_code == 503

    # 404 JSON for missing movie
    assert client.get("/api/movies/999999").status_code == 404


def test_multilingual_seed_catalogue_and_svg_poster(app, client):
    with app.app_context():
        seed_path = os.path.join(app.root_path, "datasets", "multilingual_movies_seed.csv")
        summary = import_movies_csv(seed_path)
        assert summary["inserted"] == 48
        assert summary["skipped"] == 0

        for lang in ["Kannada", "Telugu", "Tamil", "Hindi", "Malayalam", "English"]:
            count = Movie.query.filter_by(language=lang).count()
            assert count == 8, f"Expected 8 {lang} movies, got {count}"

        sample_movie = Movie.query.filter_by(language="Kannada").first()
        assert sample_movie is not None
        assert sample_movie.average_rating is None
        sample_id = sample_movie.movie_id

    poster_resp = client.get(f"/poster/{sample_id}.svg")
    assert poster_resp.status_code == 200
    assert "image/svg+xml" in poster_resp.content_type

    langs_resp = client.get("/api/languages")
    assert langs_resp.status_code == 200
    counts_by_lang = {x["name"]: x["movie_count"] for x in langs_resp.get_json()["languages"]}
    for lang in ["Kannada", "Telugu", "Tamil", "Hindi", "Malayalam", "English"]:
        assert counts_by_lang[lang] == 8
