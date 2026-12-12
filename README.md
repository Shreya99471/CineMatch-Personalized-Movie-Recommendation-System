# CineMatch — Personalized Movie Recommendation System

CineMatch is a full-stack machine learning web application built with **Flask**, **MySQL**, **Bootstrap 5**, **Chart.js**, and **Scikit-learn** that delivers personalized movie recommendations across **international and Indian cinema** (**English, Hindi, Kannada, Telugu, Tamil, and Malayalam**).

live demo
click here to explore CineMatch : https://cinematch-personalized-movie-oasx.onrender.com

---

## Table of Contents
1. [Problem Statement](#problem-statement)
2. [Project Objectives](#project-objectives)
3. [Technology Stack](#technology-stack)
4. [Key Features](#key-features)
5. [System Architecture](#system-architecture)
6. [MySQL Database Schema](#mysql-database-schema)
7. [Recommendation Algorithms](#recommendation-algorithms)
8. [Dataset & Multilingual Integration](#dataset--multilingual-integration)
9. [Installation & MySQL Setup](#installation--mysql-setup)
10. [Environment Variables](#environment-variables)
11. [Running the Application](#running-the-application)
12. [Testing Instructions](#testing-instructions)
13. [Screenshots](#screenshots)
14. [Future Enhancements](#future-enhancements)

---

## Problem Statement
Traditional movie discovery platforms either rely solely on static popularity lists or fail when recommending newly released and regional Indian-language films that lack dense historical rating matrices (the cold-start problem). Viewers who enjoy multilingual cinema (English, Hindi, Kannada, Telugu, Tamil, Malayalam) need an intelligent system that combines metadata-driven discovery with collaborative taste modeling.

## Project Objectives
- Build an end-to-end personalized movie recommendation platform with secure user accounts.
- Integrate the **MovieLens 1M** dataset for collaborative filtering without fabricating ratings for unrated Indian films.
- Support scalable metadata ingestion via **CSV import** and optional **TMDB API v3** integration.
- Implement **Content-Based Filtering**, **Sparse Collaborative Filtering**, and a configurable **Hybrid Recommendation Engine** with transparent cold-start fallbacks.
- Provide interactive user analytics powered by **Chart.js** and a normalized **MySQL 8.0** relational schema.

## Technology Stack
- **Frontend:** HTML5, CSS3, JavaScript, Bootstrap 5, Bootstrap Icons, Chart.js
- **Backend:** Python 3.12, Flask 3.1, Flask-SQLAlchemy, Werkzeug Security
- **Database:** MySQL 8.0 (via PyMySQL)
- **Machine Learning:** Pandas, NumPy, SciPy (`csr_matrix`), Scikit-learn (`TfidfVectorizer`, `cosine_similarity`)
- **Testing & Analysis:** Pytest, Jupyter Notebook (`notebooks/cinematch_eda_and_experiments.ipynb`)

## Key Features
- **Authentication & Security:** User registration, login, logout, PBKDF2/scrypt password hashing, session management, input validation.
- **Multilingual Catalogue:** Supports English, Hindi, Kannada, Telugu, Tamil, and Malayalam films with search, multi-filter (language, genre, release year), and sorting (popularity, rating, newest, title).
- **Hybrid ML Engine:** Configurable content/collaborative weights (`Hybrid Score = w_c * Content + w_cf * Collaborative`), live mode switching (`Hybrid`, `Content-Based`, `Collaborative`), and per-movie explanation badges.
- **User Ratings & Watchlist:** Full 1–5 star rating CRUD (create, update, delete) that dynamically recomputes movie averages and updates recommendations; duplicate-safe per-user watchlist.
- **Analytics Dashboard:** Live KPIs, genre distribution doughnut chart, language preference bar chart, and monthly rating activity line chart.
- **Metadata Importers:** CLI & web importers for MovieLens 1M (`.dat`), CSV files, and optional TMDB API v3 lookup.

## System Architecture
```text
Browser (Bootstrap 5 + Chart.js + Fetch API)
        │
        ▼
Flask Application Factory (app.py)
  ├── routes/auth.py            (Registration, Login, Logout, Landing)
  ├── routes/movies.py          (Explore, Search, Details, CSV/TMDB Import)
  ├── routes/recommendations.py (Hybrid, Content, Collaborative APIs & UI)
  ├── routes/watchlist.py       (Watchlist CRUD & Toggle)
  ├── routes/ratings.py         (1-5 Star Rating CRUD)
  └── routes/dashboard.py       (Dashboard Analytics & Preferences)
        │
        ├── recommendation/
        │     ├── content_based.py  (TF-IDF + Cosine Similarity)
        │     ├── collaborative.py  (Sparse Mean-Centered User-User CF)
        │     └── hybrid.py         (Weighted Blending & Cold-Start Logic)
        │
        └── models/ & database/
              └── MySQL 8.0 (7 Normalized Tables)
```

## MySQL Database Schema
Defined in `database/schema.sql` and managed via SQLAlchemy ORM:
1. `users` — Web users (`is_dataset_user=0`) and imported MovieLens profiles (`is_dataset_user=1`).
2. `movies` — Core catalogue (`movie_id`, `title`, `original_title`, `release_year`, `language`, `description`, `poster_url`, `average_rating`, `rating_count`, `popularity`, `runtime`).
3. `genres` — Normalized genre master table.
4. `movie_genres` — Many-to-many join table between `movies` and `genres`.
5. `ratings` — User 1–5 star ratings with `UNIQUE(user_id, movie_id)` and `CHECK (rating BETWEEN 1 AND 5)`.
6. `watchlist` — User saved movies with `UNIQUE(user_id, movie_id)`.
7. `user_preferences` — User preferred languages, favorite genres, and configurable hybrid weights.

## Recommendation Algorithms

### 1. Content-Based Filtering (`recommendation/content_based.py`)
- Preprocesses movie genres (3x weighted tokens), language tags (2x weighted tokens), release decade, title, original title, and synopsis.
- Builds a `TfidfVectorizer(ngram_range=(1, 2), max_features=20000)` document-term matrix.
- Computes **Cosine Similarity** for movie-to-movie similarity (`Similar Movies`) and weighted user preference + rating profile vectors.

### 2. Collaborative Filtering (`recommendation/collaborative.py`)
- Builds a `scipy.sparse.csr_matrix` over all ratings in MySQL, enabling fast similarity computation across **MovieLens 1M** (~1,000,209 ratings, ~6,040 users, ~3,900 movies).
- Mean-centers each user's ratings on rated items to adjust for user rating bias.
- Finds the top-K (`K=25`) positive-cosine-similarity neighbors and predicts unrated scores only when real neighbor support exists.
- Never fabricates CF scores for unrated movies (e.g., newly added Indian films).

### 3. Hybrid Recommendation Engine (`recommendation/hybrid.py`)
- Blends normalized scores using configurable weights (default `0.5 * Content + 0.5 * Collaborative`).
- **Cold-Start Handling:**
  - *New Users (< 3 ratings):* Uses language preferences, favorite genres, TF-IDF alignment, and popularity.
  - *Unrated Movies (Item Cold-Start):* Uses Content-Based score + preference alignment and transparently labels `cf_available = false`.

## Dataset & Multilingual Integration
- **Multilingual Starter Catalogue (`datasets/multilingual_movies_seed.csv`):** On first startup when the `movies` table is empty, CineMatch automatically seeds **48 curated films** (8 each in **Kannada, Telugu, Tamil, Hindi, Malayalam, and English**) with custom SVG posters when no external `poster_url` is set.
- **MovieLens 1M:** Download from https://grouplens.org/datasets/movielens/1m/ and place `movies.dat`, `ratings.dat`, and `users.dat` in `datasets/ml-1m/`.
- **Additional Indian Movies:** Import additional **Hindi, Kannada, Telugu, Tamil, or Malayalam** titles using `datasets/indian_movies_template.csv` or the optional TMDB API integration.

## Installation & MySQL Setup

### 1. Create Virtual Environment & Install Dependencies
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure MySQL 8.0
Start your MySQL 8.0 service and either run `database/schema.sql` directly in MySQL Workbench / CLI:
```sql
SOURCE database/schema.sql;
```
Or configure `.env` and let CineMatch create the database and tables automatically via `python -m flask --app app init-db`.

## Environment Variables
Copy `.env.example` to `.env` and update your credentials:
```bash
copy .env.example .env
```
Key variables:
- `SECRET_KEY` — Strong random string for Flask session signing
- `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`
- `HYBRID_CONTENT_WEIGHT=0.5`, `HYBRID_COLLABORATIVE_WEIGHT=0.5`
- `TMDB_API_KEY` — Optional free TMDB v3 API key from https://www.themoviedb.org/settings/api
- `USE_SQLITE_FALLBACK=false` — Set to `true` only if you want a quick local preview without MySQL running

## Running the Application
```bash
# 1. Initialize database tables
flask --app app init-db

# 2. (Optional) Import MovieLens 1M dataset
flask --app app import-movielens datasets/ml-1m

# 3. (Optional) Import Indian/custom movie CSV
flask --app app import-csv path/to/movies.csv

# 4. Launch the web server
python app.py
```
Open http://127.0.0.1:5000 in your browser.

## Testing Instructions
Run the full automated Pytest suite:
```bash
pytest -v
```
Tests verify authentication, database schema, MovieLens 1M `.dat` import, CSV import, search/filtering/sorting, rating CRUD, watchlist deduplication, TF-IDF content similarity, sparse collaborative filtering, hybrid blending, cold-start handling, dashboard analytics, and error codes.

## Screenshots
*(Add screenshots of your running Landing Page, Home Dashboard with Chart.js graphs, Movie Details, and Personalized Recommendations here for your BTech project report / GitHub portfolio.)*

## Future Enhancements
- Implicit feedback tracking (trailer views, click-through dwell time)
- Matrix factorization / Neural Collaborative Filtering (NCF) comparison in `notebooks/`
- Multi-language poster & subtitle metadata enrichment via TMDB
- Docker Compose setup bundling Flask + MySQL 8.0
