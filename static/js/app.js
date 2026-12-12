/* CineMatch Interactive Frontend Logic */

function showToast(message, type = "info") {
  let container = document.getElementById("cmToastContainer");
  if (!container) {
    container = document.createElement("div");
    container.id = "cmToastContainer";
    container.className = "toast-container-cm";
    document.body.appendChild(container);
  }
  const colorMap = {
    success: "bg-success text-white",
    danger: "bg-danger text-white",
    warning: "bg-warning text-dark",
    info: "bg-dark text-white border border-secondary",
  };
  const toastEl = document.createElement("div");
  toastEl.className = `toast align-items-center ${colorMap[type] || colorMap.info} show mb-2`;
  toastEl.setAttribute("role", "alert");
  toastEl.innerHTML = `
    <div class="d-flex">
      <div class="toast-body">${escapeHtml(message)}</div>
      <button type="button" class="btn-close btn-close-white me-2 m-auto" aria-label="Close"></button>
    </div>`;
  toastEl.querySelector(".btn-close").addEventListener("click", () => toastEl.remove());
  container.appendChild(toastEl);
  setTimeout(() => toastEl.remove(), 3500);
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// Watchlist toggle buttons across cards and movie details
document.addEventListener("click", async (event) => {
  const btn = event.target.closest(".js-watchlist-toggle");
  if (!btn) return;
  event.preventDefault();

  const movieId = Number(btn.dataset.movieId);
  if (!movieId) return;

  btn.disabled = true;
  try {
    const resp = await fetch("/api/watchlist/toggle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movie_id: movieId }),
    });
    if (resp.status === 401) {
      window.location.href = "/login";
      return;
    }
    const data = await resp.json();
    if (!resp.ok) {
      showToast(data.error || "Could not update watchlist.", "danger");
      return;
    }

    const inWatchlist = Boolean(data.in_watchlist);
    btn.classList.toggle("active", inWatchlist);
    const label = btn.querySelector(".wl-label");
    if (label) {
      label.textContent = inWatchlist ? "In Watchlist" : "Watchlist";
    } else {
      btn.textContent = inWatchlist ? "In Watchlist" : "+ Watchlist";
    }
    showToast(data.message, inWatchlist ? "success" : "info");

    // If on watchlist page and removed, fade out card
    if (!inWatchlist && btn.dataset.removeCard === "true") {
      const cardCol = btn.closest("[data-watchlist-card]");
      if (cardCol) cardCol.remove();
    }
  } catch (err) {
    showToast("Network error updating watchlist.", "danger");
  } finally {
    btn.disabled = false;
  }
});

// Interactive star rating widget
async function submitMovieRating(movieId, ratingValue, widgetEl) {
  try {
    const resp = await fetch("/api/ratings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ movie_id: movieId, rating: ratingValue }),
    });
    if (resp.status === 401) {
      window.location.href = "/login";
      return;
    }
    const data = await resp.json();
    if (!resp.ok) {
      showToast(data.error || "Failed to save rating.", "danger");
      return;
    }

    if (widgetEl) {
      widgetEl.querySelectorAll(".star-btn").forEach((s) => {
        const val = Number(s.dataset.rating);
        s.classList.toggle("filled", val <= ratingValue);
        s.innerHTML = val <= ratingValue ? "&#9733;" : "&#9734;";
      });
      const statusEl = widgetEl.querySelector(".js-rating-status");
      if (statusEl) {
        statusEl.textContent = `Your rating: ${ratingValue}/5`;
      }
      const clearBtn = widgetEl.querySelector(".js-delete-rating");
      if (clearBtn) clearBtn.classList.remove("d-none");
    }

    const avgBadge = document.getElementById("movieAvgRating");
    if (avgBadge && data.movie_average_rating !== null && data.movie_average_rating !== undefined) {
      avgBadge.textContent = `${data.movie_average_rating} / 5 (${data.movie_rating_count} ratings)`;
    }
    showToast(data.message || "Rating saved!", "success");
  } catch (err) {
    showToast("Network error saving rating.", "danger");
  }
}

document.addEventListener("click", async (event) => {
  const starBtn = event.target.closest(".star-rating-widget .star-btn");
  if (starBtn) {
    const widget = starBtn.closest(".star-rating-widget");
    const movieId = Number(widget.dataset.movieId);
    const ratingValue = Number(starBtn.dataset.rating);
    await submitMovieRating(movieId, ratingValue, widget);
    return;
  }

  const delBtn = event.target.closest(".js-delete-rating");
  if (delBtn) {
    const movieId = Number(delBtn.dataset.movieId);
    const widget = delBtn.closest(".star-rating-widget");
    try {
      const resp = await fetch(`/api/ratings/${movieId}`, { method: "DELETE" });
      const data = await resp.json();
      if (!resp.ok) {
        showToast(data.error || "Could not remove rating.", "danger");
        return;
      }
      if (widget) {
        widget.querySelectorAll(".star-btn").forEach((s) => {
          s.classList.remove("filled");
          s.innerHTML = "&#9734;";
        });
        const statusEl = widget.querySelector(".js-rating-status");
        if (statusEl) statusEl.textContent = "Not rated yet";
        delBtn.classList.add("d-none");
      }
      if (delBtn.dataset.removeRow === "true") {
        const row = delBtn.closest("[data-rating-row]");
        if (row) row.remove();
      }
      const avgBadge = document.getElementById("movieAvgRating");
      if (avgBadge) {
        avgBadge.textContent =
          data.movie_average_rating !== null && data.movie_average_rating !== undefined
            ? `${data.movie_average_rating} / 5 (${data.movie_rating_count} ratings)`
            : "No ratings yet";
      }
      showToast("Rating deleted.", "info");
    } catch (err) {
      showToast("Network error deleting rating.", "danger");
    }
  }
});

// Dashboard Chart.js rendering
function initDashboardCharts(analyticsData) {
  if (!analyticsData || typeof Chart === "undefined") return;
  const charts = analyticsData.charts || {};

  Chart.defaults.color = "#cbd5e1";
  Chart.defaults.borderColor = "rgba(255,255,255,0.08)";

  const genreCanvas = document.getElementById("genreDistributionChart");
  if (genreCanvas && charts.genre_distribution) {
    const labels = charts.genre_distribution.labels.length
      ? charts.genre_distribution.labels
      : ["No ratings yet"];
    const values = charts.genre_distribution.values.length
      ? charts.genre_distribution.values
      : [1];
    new Chart(genreCanvas, {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data: values,
            backgroundColor: [
              "#e50914",
              "#f5c518",
              "#2dd4bf",
              "#38bdf8",
              "#a855f7",
              "#fb923c",
              "#4ade80",
              "#f472b6",
            ],
            borderWidth: 0,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { position: "bottom" } },
      },
    });
  }

  const langCanvas = document.getElementById("languagePreferenceChart");
  if (langCanvas && charts.language_distribution) {
    new Chart(langCanvas, {
      type: "bar",
      data: {
        labels: charts.language_distribution.labels,
        datasets: [
          {
            label: "Movies Rated",
            data: charts.language_distribution.values,
            backgroundColor: "#f5c518",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
      },
    });
  }

  const monthCanvas = document.getElementById("monthlyActivityChart");
  if (monthCanvas && charts.monthly_activity) {
    const labels = charts.monthly_activity.labels.length
      ? charts.monthly_activity.labels
      : ["Current"];
    const values = charts.monthly_activity.values.length
      ? charts.monthly_activity.values
      : [0];
    new Chart(monthCanvas, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: "Ratings Submitted",
            data: values,
            borderColor: "#2dd4bf",
            backgroundColor: "rgba(45, 212, 191, 0.15)",
            fill: true,
            tension: 0.35,
          },
        ],
      },
      options: {
        responsive: true,
        scales: { y: { beginAtZero: true, ticks: { precision: 0 } } },
      },
    });
  }
}

// Profile preferences & CSV/TMDB import handlers
document.addEventListener("DOMContentLoaded", () => {
  const prefForm = document.getElementById("preferencesForm");
  if (prefForm) {
    prefForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const languages = Array.from(
        prefForm.querySelectorAll('input[name="preferred_languages"]:checked')
      ).map((el) => el.value);
      const genres = Array.from(
        prefForm.querySelectorAll('input[name="favorite_genres"]:checked')
      ).map((el) => el.value);
      const cw = Number(prefForm.querySelector("#prefContentWeight")?.value ?? 0.5);
      const cfw = Number(prefForm.querySelector("#prefCollabWeight")?.value ?? 0.5);

      const resp = await fetch("/api/preferences", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          preferred_languages: languages,
          favorite_genres: genres,
          content_weight: cw,
          collaborative_weight: cfw,
        }),
      });
      const data = await resp.json();
      if (resp.ok) {
        showToast(data.message || "Preferences saved!", "success");
      } else {
        showToast(data.error || "Could not save preferences.", "danger");
      }
    });
  }

  const csvForm = document.getElementById("csvImportForm");
  if (csvForm) {
    csvForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const fileInput = csvForm.querySelector('input[name="file"]');
      if (!fileInput || !fileInput.files.length) {
        showToast("Please select a CSV file first.", "warning");
        return;
      }
      const formData = new FormData(csvForm);
      const statusBox = document.getElementById("importStatusBox");
      statusBox.textContent = "Importing CSV metadata...";
      const resp = await fetch("/api/movies/import-csv", { method: "POST", body: formData });
      const data = await resp.json();
      if (resp.ok) {
        statusBox.className = "alert alert-success mt-3";
        statusBox.textContent = `Imported ${data.summary.inserted} movies (skipped ${data.summary.skipped}).`;
        showToast("CSV import succeeded!", "success");
      } else {
        statusBox.className = "alert alert-danger mt-3";
        statusBox.textContent = data.error || "CSV import failed.";
      }
    });
  }

  const tmdbSearchForm = document.getElementById("tmdbSearchForm");
  if (tmdbSearchForm) {
    tmdbSearchForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const q = document.getElementById("tmdbQuery").value.trim();
      const lang = document.getElementById("tmdbLang").value;
      const resultsEl = document.getElementById("tmdbResults");
      resultsEl.innerHTML = '<div class="text-muted small">Searching TMDB...</div>';
      const params = new URLSearchParams();
      if (q) params.set("q", q);
      if (lang) params.set("language", lang);

      const resp = await fetch(`/api/tmdb/search?${params.toString()}`);
      const data = await resp.json();
      if (!resp.ok) {
        resultsEl.innerHTML = `<div class="alert alert-warning small mb-0">${escapeHtml(data.error || "TMDB unavailable")}</div>`;
        return;
      }
      if (!data.results || !data.results.length) {
        resultsEl.innerHTML = '<div class="text-muted small">No TMDB results found.</div>';
        return;
      }
      resultsEl.innerHTML = data.results
        .map(
          (m) => `
          <div class="d-flex justify-content-between align-items-center p-2 border-bottom border-secondary border-opacity-25">
            <div>
              <strong>${escapeHtml(m.title)}</strong>
              <span class="text-muted small ms-2">(${escapeHtml((m.release_date || "").slice(0, 4) || "N/A")} · ${escapeHtml((m.original_language || "").toUpperCase())})</span>
            </div>
            <button type="button" class="btn btn-sm btn-cm-outline js-import-tmdb-id" data-tmdb-id="${Number(m.id)}">Import</button>
          </div>`
        )
        .join("");
    });
  }

  document.addEventListener("click", async (e) => {
    const btn = e.target.closest(".js-import-tmdb-id");
    if (!btn) return;
    const tmdbId = Number(btn.dataset.tmdbId);
    btn.disabled = true;
    btn.textContent = "Importing...";
    const resp = await fetch("/api/movies/import-tmdb", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tmdb_ids: [tmdbId] }),
    });
    const data = await resp.json();
    if (resp.ok) {
      btn.textContent = "Imported";
      showToast(`TMDB import: ${data.summary.inserted} added, ${data.summary.skipped} skipped.`, "success");
    } else {
      btn.disabled = false;
      btn.textContent = "Import";
      showToast(data.error || "TMDB import failed.", "danger");
    }
  });
});
