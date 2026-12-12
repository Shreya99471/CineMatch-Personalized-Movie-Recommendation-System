"""Main Flask application factory and CLI entry point for CineMatch."""

import click
from flask import Flask, jsonify, render_template, request

from config import Config
from database.db import db, init_db
from database.import_data import TMDBClient, import_movielens_1m, import_movies_csv
from recommendation.hybrid import HybridRecommender
from routes import get_current_user
from routes.auth import auth_bp
from routes.dashboard import dashboard_bp
from routes.movies import movies_bp
from routes.ratings import ratings_bp
from routes.recommendations import recommendations_bp
from routes.watchlist import watchlist_bp


def create_app(config_class=Config, initialize_database: bool = True) -> Flask:
    """Create and configure the CineMatch Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)

    app.extensions["cinematch_recommender"] = HybridRecommender(
        default_content_weight=app.config.get("HYBRID_CONTENT_WEIGHT", 0.5),
        default_cf_weight=app.config.get("HYBRID_COLLABORATIVE_WEIGHT", 0.5),
        min_ratings_for_cf=app.config.get("MIN_RATINGS_FOR_CF", 3),
        cf_top_k_neighbors=app.config.get("CF_TOP_K_NEIGHBORS", 25),
    )

    if initialize_database:
        ok, msg = init_db(app)
        app.config["DB_INITIALIZED"] = ok
        app.config["DB_INIT_MESSAGE"] = msg
        if not ok:
            app.logger.warning("Database initialization warning: %s", msg)

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(movies_bp)
    app.register_blueprint(recommendations_bp)
    app.register_blueprint(watchlist_bp)
    app.register_blueprint(ratings_bp)
    app.register_blueprint(dashboard_bp)

    @app.context_processor
    def inject_globals():
        return {
            "current_user": get_current_user(),
            "supported_languages": app.config.get("SUPPORTED_LANGUAGES", []),
        }

    @app.errorhandler(404)
    def handle_404(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found."}), 404
        return render_template("error.html", code=404, message="Page not found."), 404

    @app.errorhandler(500)
    def handle_500(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error."}), 500
        return render_template(
            "error.html",
            code=500,
            message="An unexpected server error occurred. Please check database connectivity.",
        ), 500

    _register_cli_commands(app)
    return app


def _register_cli_commands(app: Flask) -> None:
    @app.cli.command("init-db")
    def cli_init_db():
        """Initialize MySQL schema and seed baseline genres."""
        ok, msg = init_db(app)
        click.echo(msg)
        if not ok:
            raise click.ClickException(msg)

    @app.cli.command("import-movielens")
    @click.argument("data_dir")
    @click.option("--max-ratings", type=int, default=None, help="Limit number of ratings imported.")
    def cli_import_movielens(data_dir: str, max_ratings: int | None):
        """Import MovieLens 1M dataset from DATA_DIR (movies.dat, users.dat, ratings.dat)."""
        with app.app_context():
            summary = import_movielens_1m(data_dir, max_ratings=max_ratings)
            click.echo(f"MovieLens 1M import complete: {summary}")

    @app.cli.command("import-csv")
    @click.argument("csv_path")
    @click.option("--language", default=None, help="Fallback language if column is missing.")
    def cli_import_csv(csv_path: str, language: str | None):
        """Import movie metadata from a CSV file."""
        with app.app_context():
            summary = import_movies_csv(csv_path, default_language=language)
            click.echo(f"CSV import complete: {summary}")

    @app.cli.command("import-tmdb-language")
    @click.argument("language")
    @click.option("--pages", default=1, type=int, help="Number of TMDB discover pages.")
    def cli_import_tmdb_lang(language: str, pages: int):
        """Discover and import real movies for a supported language via TMDB API."""
        client = TMDBClient(app.config.get("TMDB_API_KEY", ""))
        if not client.is_configured:
            raise click.ClickException(
                "TMDB_API_KEY is not set. Add TMDB_API_KEY to .env first."
            )
        with app.app_context():
            tmdb_ids = []
            for p in range(1, max(1, pages) + 1):
                for item in client.discover_by_language(language, page=p):
                    if item.get("id"):
                        tmdb_ids.append(int(item["id"]))
            summary = client.import_movies_by_ids(tmdb_ids)
            click.echo(f"TMDB {language} import complete: {summary}")


if __name__ == "__main__":
    application = create_app()
    if not application.config.get("DB_INITIALIZED", False):
        print(
            "\n[CineMatch Startup Notice] Database is not initialized yet:\n"
            f"  {application.config.get('DB_INIT_MESSAGE')}\n"
            "  Configure MYSQL_* in .env (or set USE_SQLITE_FALLBACK=true for quick local preview).\n"
        )
    application.run(host="127.0.0.1", port=5000, debug=True)
