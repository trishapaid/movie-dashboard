import os
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
import plotly.express as px
import requests
import streamlit as st
from dotenv import load_dotenv

# Must be the first Streamlit command
st.set_page_config(page_title="Now Trending", layout="wide")

# Fonts, colors and layout live in style.css (the base theme is in .streamlit/config.toml)
css = Path(__file__).with_name("style.css").read_text(encoding="utf-8")
st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

load_dotenv()
API_KEY = os.getenv("TMDB_API_KEY")
OMDB_API_KEY = os.getenv("OMDB_API_KEY")  # optional: adds IMDb, Rotten Tomatoes and Metacritic ratings
BASE_URL = "https://api.themoviedb.org/3"

IMAGE_URL = "https://image.tmdb.org/t/p"

SAGE = "#4F6F55"
SAGE_SOFT = "#8FB092"
PINK = "#E390A1"
TEXT = "#2F3E33"
GRID = "#E3E8E0"


def style_chart(fig):
    """Give every chart the same soft, uncluttered look."""
    fig.update_layout(
        margin=dict(t=10, l=10, r=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",  # transparent so the page color shows through
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Helvetica Neue, Helvetica, Arial, sans-serif", color=TEXT, size=14),
        hoverlabel=dict(bgcolor="white", font_color=TEXT),
        showlegend=False,
    )
    fig.update_xaxes(gridcolor=GRID, zeroline=False)
    fig.update_yaxes(gridcolor=GRID, zeroline=False)
    return fig


def movie_year(movie):
    return (movie.get("release_date") or "")[:4] or "Year unknown"


def poster_card(movie, rank=None, show_overview=False):
    """Build the HTML for one poster (poster_grid makes it clickable)."""
    # escape() stops any special characters in the movie data from breaking the page
    title = escape(movie.get("title") or "Unknown title")
    if movie.get("poster_path"):
        image = f'<img src="{IMAGE_URL}/w342{escape(movie["poster_path"])}" alt="{title} poster" loading="lazy">'
    else:
        image = '<div class="no-poster">No poster available</div>'
    badge = f'<div class="rank">{rank}</div>' if rank else ""
    votes = movie.get("vote_count") or 0
    rating = f"★ {movie.get('vote_average', 0):.1f}" if votes else "Not rated yet"
    if show_overview and votes:
        rating += f" ({votes:,} votes)"
    overview = ""
    if show_overview:
        overview = f'<div class="poster-overview">{escape(movie.get("overview") or "No overview available.")}</div>'
    return (
        f'<div class="poster">'
        f'<div class="poster-frame">{image}{badge}</div>'
        f'<div class="poster-title">{title}</div>'
        f'<div class="poster-meta">{movie_year(movie)} · {rating}</div>{overview}</div>'
    )


def show_html(html):
    st.markdown(html.replace("\n", " "), unsafe_allow_html=True)


def poster_grid(movies, name, first_rank=None, show_overview=False):
    """Show a grid of clickable posters and return the movie that was clicked, if any."""
    clicked = None
    with st.container(key=f"grid_{name}"):
        for i, movie in enumerate(movies):
            with st.container(key=f"card_{name}_{movie['id']}"):
                rank = first_rank + i if first_rank else None
                show_html(poster_card(movie, rank=rank, show_overview=show_overview))
                # style.css stretches this button invisibly over the whole poster
                label = f"View details for {movie.get('title') or 'this movie'}"
                if st.button(label, key=f"open_{name}_{movie['id']}"):
                    clicked = movie
    return clicked


class TMDBError(Exception):
    """Raised when TMDB can't be reached or returns an error."""


def tmdb_get(path, **params):
    """Call the TMDB API and return the JSON response."""
    params["api_key"] = API_KEY
    try:
        response = requests.get(f"{BASE_URL}{path}", params=params, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        # The original error includes the full URL with the API key, so don't pass it on
        raise TMDBError("Could not load data from TMDB") from None


# The loading message is off because it shifts the page and resets the open tab
@st.cache_data(ttl=900, show_spinner=False)  # refresh every 15 minutes
def get_trending_movies(pages=5):
    """Get this week's trending movies (TMDB returns 20 per page)."""
    movies = {}
    for page in range(1, pages + 1):
        for movie in tmdb_get("/trending/movie/week", page=page)["results"]:
            movies[movie["id"]] = movie  # using the ID as the key removes repeats
    return list(movies.values())


@st.cache_data(ttl=3600, show_spinner=False)  # refresh hourly
def get_genres():
    return tmdb_get("/genre/movie/list")["genres"]


@st.cache_data(ttl=3600, show_spinner=False)  # refresh hourly
def search_movies(query):
    return tmdb_get("/search/movie", query=query)["results"]


@st.cache_data(ttl=3600, show_spinner=False)  # refresh hourly
def get_movie_details(movie_id):
    """Get one movie's full details, including its cast and crew."""
    return tmdb_get(f"/movie/{movie_id}", append_to_response="credits")


@st.cache_data(ttl=86400, show_spinner=False)  # refresh daily to stay under OMDb's request limit
def fetch_omdb(imdb_id):
    """Look up a movie on OMDb, which has ratings that TMDB doesn't provide."""
    # Errors are raised, not returned, so that a failed lookup isn't cached
    response = requests.get(
        "https://www.omdbapi.com/", params={"i": imdb_id, "apikey": OMDB_API_KEY}, timeout=10
    )
    response.raise_for_status()
    data = response.json()
    if data.get("Response") != "True":
        raise ValueError("OMDb returned an error")
    return data


def get_outside_ratings(imdb_id):
    """Return (site, rating) pairs from OMDb, skipping any that aren't available."""
    if not OMDB_API_KEY or not imdb_id:
        return []
    try:
        data = fetch_omdb(imdb_id)
    except (requests.RequestException, ValueError):
        return []
    by_source = {item["Source"]: item["Value"] for item in data.get("Ratings") or []}
    ratings = [
        ("IMDb", by_source.get("Internet Movie Database")),
        ("Rotten Tomatoes", by_source.get("Rotten Tomatoes")),
        ("Metacritic", by_source.get("Metacritic")),
    ]
    return [(site, value) for site, value in ratings if value and value != "N/A"]


def may_be_in_theaters(movie):
    """Guess from the release date: out in the last 6 months, or due within 30 days."""
    try:
        released = date.fromisoformat(movie.get("release_date") or "")
    except ValueError:
        return False
    return date.today() - timedelta(days=180) <= released <= date.today() + timedelta(days=30)


def showtimes_finder(title):
    """Ask for a ZIP code and link to a showtimes search for this movie."""
    zip_col, button_col = st.columns(2, vertical_alignment="bottom")
    zip_code = zip_col.text_input(
        "ZIP code", value=st.session_state.get("zip_code", ""), max_chars=5, placeholder="e.g. 53703"
    ).strip()
    is_valid = len(zip_code) == 5 and zip_code.isascii() and zip_code.isdigit()
    if is_valid:
        st.session_state["zip_code"] = zip_code  # remember it for the next movie
    elif zip_code:
        st.caption("Enter a 5-digit ZIP code.")
    search = quote_plus(f"{title} showtimes near {zip_code}")
    button_col.link_button(
        "Find showtimes", f"https://www.google.com/search?q={search}",
        disabled=not is_valid, use_container_width=True,
    )


@st.dialog("Movie details", width="large")
def show_movie_details(movie):
    """Open a pop-up with more about one movie."""
    try:
        details = get_movie_details(movie["id"])
    except TMDBError:
        details = movie  # still show the basics we already have
        st.warning("Some details couldn't be loaded right now.")

    ratings = get_outside_ratings(details.get("imdb_id"))
    if details.get("vote_count"):
        ratings.append(("TMDB", f"{details.get('vote_average', 0):.1f}/10"))
    ratings_html = "".join(
        f'<span class="rating"><b>{site}</b> {escape(value)}</span>' for site, value in ratings
    ) or '<span class="rating">Not rated yet</span>'
    meta = [movie_year(details)]
    if details.get("runtime"):
        hours, minutes = divmod(details["runtime"], 60)
        meta.append(f"{hours}h {minutes}m" if hours else f"{minutes}m")

    credits = details.get("credits", {})
    facts = [
        ("Genres", [g["name"] for g in details.get("genres", [])]),
        ("Director", [c["name"] for c in credits.get("crew", []) if c.get("job") == "Director"]),
        ("Cast", [c["name"] for c in credits.get("cast", [])[:6]]),
    ]
    facts_html = "".join(
        f'<div class="detail-fact"><b>{label}:</b> {escape(", ".join(names))}</div>'
        for label, names in facts if names
    )
    poster = ""
    if details.get("poster_path"):
        poster = f'<img class="detail-poster" src="{IMAGE_URL}/w342{escape(details["poster_path"])}" alt="">'
    show_html(
        f'<div class="detail">{poster}<div>'
        f'<div class="detail-title">{escape(details.get("title") or "Unknown title")}</div>'
        f'<div class="hero-meta">{" · ".join(meta)}</div>'
        f'<div class="ratings">{ratings_html}</div>'
        f'<p>{escape(details.get("overview") or "No overview available.")}</p>'
        f"{facts_html}</div></div>"
    )
    if may_be_in_theaters(details):
        showtimes_finder(details.get("title") or "")


show_html(
    '<div class="brand">Now Trending'
    '<div class="brand-sub">This week\'s most popular movies, live from TMDB</div></div>'
)

if not API_KEY:
    st.error("No TMDB_API_KEY found. Put it in a .env file next to app.py.")
    st.stop()

try:
    movies = get_trending_movies()
    genres = get_genres()
except TMDBError:
    st.error("Movie data isn't available right now. Please try again in a few minutes.")
    st.stop()
genre_map = {g["id"]: g["name"] for g in genres}

# --- Featured movie and posters ---
top_movie = movies[0]
backdrop = ""
if top_movie.get("backdrop_path"):
    backdrop = f'<img class="hero-image" src="{IMAGE_URL}/w1280{escape(top_movie["backdrop_path"])}" alt="">'
top_genres = ", ".join(genre_map.get(i, "Unknown") for i in top_movie["genre_ids"][:3])
top_rating = f"★ {top_movie['vote_average']:.1f}" if top_movie.get("vote_count") else "Not rated yet"
show_html(
    '<div class="hero"><div>'
    '<span class="hero-tag">#1 trending this week</span>'
    f'<div class="hero-title">{escape(top_movie["title"])}</div>'
    f'<div class="hero-meta">{top_rating} · {movie_year(top_movie)} · {escape(top_genres)}</div>'
    f'<div class="hero-overview">{escape(top_movie.get("overview") or "")}</div>'
    f"</div>{backdrop}</div>"
)
show_html('<div class="section">Also trending</div>')
clicked_movie = poster_grid(movies[1:7], "trending", first_rank=2)
show_html('<div class="section">Dig deeper</div>')

# --- Build the main table ---
df = pd.DataFrame(movies)
df = df[["title", "vote_average", "vote_count", "popularity", "release_date", "genre_ids"]]
df = df[df["vote_average"] > 0].copy()  # drop movies with no ratings yet
df["rating"] = df["vote_average"].round(1)
# If two movies share a title, add the year so they stay separate on the chart
same_title = df["title"].duplicated(keep=False)
df.loc[same_title, "title"] += " (" + df["release_date"].fillna("").str[:4] + ")"
# Turn each movie's list of genre IDs into a list of genre names
df["genres"] = df["genre_ids"].apply(lambda ids: [genre_map.get(i, "Unknown") for i in ids])

tab_trends, tab_search = st.tabs(["Trends", "Search"])

# ===================== Trends tab =====================
with tab_trends:
    # --- Filters ---
    f1, f2, f3 = st.columns(3, gap="large")
    all_genres = sorted({g for genre_list in df["genres"] for g in genre_list})
    selected_genres = f1.multiselect("Genres", all_genres, placeholder="All genres")
    min_rating = f2.slider("Minimum rating", min_value=0.0, max_value=10.0, value=0.0, step=0.5, format="%.1f")
    min_votes = f3.select_slider(
        "Minimum number of votes",
        options=[0, 10, 50, 100, 500, 1000, 5000],
        value=50,
        help="Ratings based on only a few votes are less reliable.",
    )

    df_filtered = df[(df["rating"] >= min_rating) & (df["vote_count"] >= min_votes)]
    if selected_genres:
        # Keep a movie if it has at least one of the selected genres
        has_selected_genre = df_filtered["genres"].apply(
            lambda genre_list: any(g in selected_genres for g in genre_list)
        )
        df_filtered = df_filtered[has_selected_genre]

    if df_filtered.empty:
        st.warning("No movies match these filters. Try lowering the rating or votes, or picking other genres.")
    else:
        # --- Key stats row ---
        genre_counts = Counter(g for genre_list in df_filtered["genres"] for g in genre_list)
        top_genre = genre_counts.most_common(1)[0][0] if genre_counts else "—"

        stats = [
            ("Movies shown", f"{len(df_filtered)} of {len(df)}"),
            ("Average rating", f"{df_filtered['rating'].mean():.1f}"),
            ("Top genre", top_genre),
        ]
        stat_cards = "".join(
            f'<div class="stat"><div class="stat-label">{label}</div><div class="stat-value">{escape(value)}</div></div>'
            for label, value in stats
        )
        show_html(f'<div class="stats">{stat_cards}</div>')

        # --- Ratings chart ---
        st.subheader("Top 10 by Rating")
        df_top = df_filtered.sort_values(["vote_average", "vote_count"], ascending=False).head(10)
        st.caption("The highest-rated movies trending this week, out of 10.")
        fig = px.bar(
            df_top,
            x="rating",
            y="title",
            orientation="h",
            text="rating",
            custom_data=["vote_count"],
            labels={"rating": "", "title": ""},
            height=44 * len(df_top) + 30,
        )
        # Highlight the highest-rated movie in pink
        fig.update_traces(
            marker_color=[PINK] + [SAGE_SOFT] * (len(df_top) - 1),
            marker_cornerradius=8,
            width=0.42,  # slim bars with space between them
            texttemplate="<b>%{x:.1f}</b>",
            textposition="outside",
            cliponaxis=False,  # keeps the labels from being cut off on phones
            hovertemplate="<b>%{y}</b><br>Rating = %{x:.1f}<br>Votes = %{customdata[0]:,}<extra></extra>",
        )
        fig = style_chart(fig)
        fig.update_layout(margin_r=35)
        fig.update_xaxes(range=[0, 10], visible=False)  # each bar is labeled, so no axis is needed
        # Highest rating at the top
        fig.update_yaxes(categoryorder="array", categoryarray=df_top["title"].tolist()[::-1], showgrid=False,
                         tickfont=dict(size=14, color=TEXT), ticksuffix="  ")
        st.plotly_chart(fig, use_container_width=True)

        # --- Genres and scatter plot side by side ---
        left, right = st.columns(2)

        with left:
            st.subheader("Trending Genres")
            df_genres = pd.DataFrame(genre_counts.most_common(), columns=["Genre", "Count"])
            fig2 = px.bar(
                df_genres,
                x="Genre",
                y="Count",
                labels={"Genre": "", "Count": "Number of movies"},
                height=420,
            )
            fig2.update_traces(
                marker_color=[PINK] + [SAGE_SOFT] * (len(df_genres) - 1),
                hovertemplate="<b>%{x}</b><br>Number of movies = %{y}<extra></extra>",
            )
            fig2 = style_chart(fig2)
            fig2.update_xaxes(tickangle=-45)
            st.plotly_chart(fig2, use_container_width=True)

        with right:
            st.subheader("Popularity vs. Rating")
            fig3 = px.scatter(
                df_filtered,
                x="popularity",
                y="rating",
                log_x=True,  # keeps a few very popular movies from squashing the rest
                hover_name="title",
                custom_data=["vote_count"],
                labels={"popularity": "Popularity (TMDB score, log scale)", "rating": "Rating"},
                color_discrete_sequence=[SAGE],
                height=420,
            )
            fig3.update_traces(
                marker=dict(size=11, opacity=0.8, line=dict(width=1, color="white")),
                hovertemplate="<b>%{hovertext}</b><br>Popularity = %{x:.0f}<br>Rating = %{y}<br>Votes = %{customdata[0]:,}<extra></extra>",
            )
            fig3 = style_chart(fig3)
            fig3.update_xaxes(showgrid=False, tickvals=[10, 30, 100, 300, 1000, 3000])
            st.plotly_chart(fig3, use_container_width=True)

# ===================== Search tab =====================
with tab_search:
    query = st.text_input("Search for a movie", placeholder="e.g. Inception")
    num_results = st.slider("Number of results", min_value=1, max_value=20, value=10)

    if query:
        try:
            results = search_movies(query)
            if not results:
                st.info("No movies found.")
        except TMDBError:
            st.error("Search isn't available right now. Please try again in a few minutes.")
            results = []
        if results:
            clicked_movie = poster_grid(results[:num_results], "search", show_overview=True) or clicked_movie

show_html(
    '<div class="credit">Movie data and images from TMDB. '
    "This product uses the TMDB API but is not endorsed or certified by TMDB.</div>"
)

if clicked_movie:
    show_movie_details(clicked_movie)
