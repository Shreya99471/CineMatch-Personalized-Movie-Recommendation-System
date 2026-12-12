-- CineMatch MySQL 8.0 Database Schema
-- Normalized 7-table relational schema for Personalized Movie Recommendation System

CREATE DATABASE IF NOT EXISTS cinematch_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE cinematch_db;

-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(80) NOT NULL,
    email VARCHAR(120) NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(120) NULL,
    is_dataset_user TINYINT(1) NOT NULL DEFAULT 0,
    external_user_id INT NULL,
    gender VARCHAR(10) NULL,
    age_group INT NULL,
    occupation INT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_users_username UNIQUE (username),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT uq_users_external_id UNIQUE (external_user_id),
    INDEX idx_users_dataset (is_dataset_user)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Movies Table
CREATE TABLE IF NOT EXISTS movies (
    movie_id INT AUTO_INCREMENT PRIMARY KEY,
    external_movielens_id INT NULL,
    tmdb_id INT NULL,
    title VARCHAR(255) NOT NULL,
    original_title VARCHAR(255) NULL,
    release_year INT NULL,
    language VARCHAR(50) NOT NULL DEFAULT 'English',
    genres_text VARCHAR(255) NULL,
    description TEXT NULL,
    poster_url VARCHAR(500) NULL,
    average_rating FLOAT NULL,
    rating_count INT NOT NULL DEFAULT 0,
    popularity FLOAT NOT NULL DEFAULT 0.0,
    runtime INT NULL,
    metadata_source VARCHAR(50) NOT NULL DEFAULT 'manual',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_movies_movielens_id UNIQUE (external_movielens_id),
    CONSTRAINT uq_movies_tmdb_id UNIQUE (tmdb_id),
    INDEX idx_movies_title (title),
    INDEX idx_movies_language (language),
    INDEX idx_movies_release_year (release_year),
    INDEX idx_movies_avg_rating (average_rating),
    INDEX idx_movies_popularity (popularity),
    INDEX idx_movies_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Genres Table
CREATE TABLE IF NOT EXISTS genres (
    genre_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(60) NOT NULL,
    CONSTRAINT uq_genres_name UNIQUE (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Movie-Genres Join Table (Many-to-Many)
CREATE TABLE IF NOT EXISTS movie_genres (
    movie_id INT NOT NULL,
    genre_id INT NOT NULL,
    PRIMARY KEY (movie_id, genre_id),
    CONSTRAINT fk_mg_movie FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE,
    CONSTRAINT fk_mg_genre FOREIGN KEY (genre_id) REFERENCES genres(genre_id) ON DELETE CASCADE,
    INDEX idx_mg_genre_id (genre_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Ratings Table
CREATE TABLE IF NOT EXISTS ratings (
    rating_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    movie_id INT NOT NULL,
    rating TINYINT NOT NULL,
    rated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    source VARCHAR(30) NOT NULL DEFAULT 'web',
    CONSTRAINT chk_ratings_range CHECK (rating BETWEEN 1 AND 5),
    CONSTRAINT uq_user_movie_rating UNIQUE (user_id, movie_id),
    CONSTRAINT fk_ratings_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_ratings_movie FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE,
    INDEX idx_ratings_user_id (user_id),
    INDEX idx_ratings_movie_id (movie_id),
    INDEX idx_ratings_rated_at (rated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Watchlist Table
CREATE TABLE IF NOT EXISTS watchlist (
    watchlist_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    movie_id INT NOT NULL,
    added_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_movie_watchlist UNIQUE (user_id, movie_id),
    CONSTRAINT fk_watchlist_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    CONSTRAINT fk_watchlist_movie FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE,
    INDEX idx_watchlist_user_id (user_id),
    INDEX idx_watchlist_movie_id (movie_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. User Preferences Table
CREATE TABLE IF NOT EXISTS user_preferences (
    preference_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    preferred_languages VARCHAR(255) NOT NULL DEFAULT 'English',
    favorite_genres VARCHAR(500) NOT NULL DEFAULT '',
    content_weight FLOAT NOT NULL DEFAULT 0.5,
    collaborative_weight FLOAT NOT NULL DEFAULT 0.5,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_user_preferences_user UNIQUE (user_id),
    CONSTRAINT fk_pref_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
