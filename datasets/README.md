# CineMatch Datasets Guide

CineMatch separates **rating data** (MovieLens 1M) from **multilingual movie metadata** (CSV import and optional TMDB API integration) so that no ratings or metadata are ever fabricated.

---

## 1. MovieLens 1M Dataset (Ratings & English Baseline Catalogue)

Download the official **MovieLens 1M** dataset from GroupLens:
- URL: https://grouplens.org/datasets/movielens/1m/
- Extract `ml-1m.zip` into `datasets/ml-1m/` so the folder contains:
  - `datasets/ml-1m/movies.dat`
  - `datasets/ml-1m/ratings.dat`
  - `datasets/ml-1m/users.dat`

Import into your configured MySQL database:
```bash
python app.py import-movielens datasets/ml-1m
```
*(Optional: add `--max-ratings 100000` during quick local testing.)*

> **Important Note:** MovieLens 1M primarily contains English-language movies. It does not provide Indian-language movie ratings, and CineMatch never fabricates ratings for Indian movies.

---

## 2. Indian & International Movie Metadata via CSV

You can import genuine Indian-language movies (**Hindi, Kannada, Telugu, Tamil, Malayalam**) or additional English films using CSV files.

A header template is provided in `datasets/indian_movies_template.csv` with these columns:
- `title` (required)
- `original_title`
- `release_year`
- `language` (`English`, `Hindi`, `Kannada`, `Telugu`, `Tamil`, `Malayalam`)
- `genres` (comma or pipe-separated, e.g., `Action, Drama`)
- `description`
- `poster_url`
- `runtime` (minutes)
- `popularity`
- `tmdb_id` (optional)

Import via CLI:
```bash
python app.py import-csv path/to/your_movies.csv
```
Or upload the CSV directly inside the CineMatch web app under **Profile -> Catalogue Importer**.

---

## 3. Optional TMDB API v3 Integration

If you set a free `TMDB_API_KEY` in `.env`, CineMatch can search and import real metadata and poster URLs for **English, Hindi, Kannada, Telugu, Tamil, and Malayalam** movies directly from TMDB.
- Imported movies start with `average_rating = NULL` and `rating_count = 0` until real users rate them.
- Cold-start and content-based recommendations work immediately for newly imported Indian movies using their genres, descriptions, and language!
