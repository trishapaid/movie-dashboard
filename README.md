# Now Trending

An interactive movie dashboard for exploring this week's trending movies, built with Python and Streamlit. It uses live data from the [TMDB API](https://developer.themoviedb.org/docs).

**[Try the live app](https://trisha-movie-dashboard.streamlit.app/)**

![Now Trending dashboard showing this week's top trending movies](screenshot.png)

## Features

- **Featured movie and posters:** the week's top trending movies; click one to open its own page with ratings, runtime, director, cast, and overview
- **Where to watch:** US theater release date and streaming, rental, and purchase options for each movie
- **Trends:** charts of the top-rated movies, the most common genres, and popularity vs. rating, based on about 100 trending movies
- **Filters:** narrow the charts by genre, minimum rating, and minimum number of votes
- **Search:** look up any movie to see its poster, rating, release year, and overview
- **Caching:** API responses are cached, so changing a filter doesn't trigger repeat requests

## Built with

Python, Streamlit, pandas, Plotly, and Requests

## Run it locally

1. Clone the repo and install the requirements:

   ```bash
   git clone https://github.com/trishapaid/movie-dashboard.git
   cd movie-dashboard
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Create a free [TMDB account](https://www.themoviedb.org/signup) and request an API key in your account's API settings.

3. Create a file named `.env` next to `app.py` and add your key:

   ```
   TMDB_API_KEY=your_key_here
   ```

   Optional: to show IMDb, Rotten Tomatoes, and Metacritic ratings, get a free key from [OMDb](https://www.omdbapi.com/apikey.aspx) and add it as `OMDB_API_KEY=your_key_here`.

4. Start the app:

   ```bash
   streamlit run app.py
   ```

## Credits

Movie data and images come from [TMDB](https://www.themoviedb.org/). This product uses the TMDB API but is not endorsed or certified by TMDB.
