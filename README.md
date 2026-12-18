# Analyzing Steam Review and Playtime Trends

**Group 11** · Moritz Franke (7711086) · Johannes Wagener (6988371) · Alexey Potemkin (7723294)

**Repository:** https://github.com/LittleIronclad/Data_Illiteracy_Project

---

## 1. Project idea

Steam reviews are a simple thumbs up / thumbs down, but each review also records how long the author had played the game when writing it. We want to use this to find out how player opinion changes the longer people play: do players become more positive as they get into a game, and is there a point after which opinions turn negative again (burnout, grind, long-term issues)?

## 2. Research questions

**RQ1:** How does the share of positive reviews change with relative playtime, and is there a "sweet spot" after which it drops again?

**RQ2:** Do genres differ in this pattern? Do players of some genres stay positive longer than others?

## 3. Dataset

All data comes from public Steam endpoints.

| Data | Source | Fields we use |
|---|---|---|
| User reviews | Steam Web API: `IUserReviewsService/GetAppReviews` | `recommendationid`, `voted_up`, `timestamp_created`, `language`, `steam_purchase`, `received_for_free`, `written_during_early_access`, `refunded` |
| Review author info | Returned with each review | `playtime_at_review`, `playtime_forever` (both in minutes) |
| Game info | Steam Store `appdetails` endpoint | app name, genres, release date |

- An API key is optional for the reviews endpoint, but with a key we get a higher rate limit, so we will register one.
- Reviews are paged with a cursor (max. 100 per request), so we can download the full review history of a game.


## 4. Scope

- **Games:** a selection of popular games from several genres (e.g. Action, RPG, Strategy, Simulation, Indie, Casual). We will choose games with enough reviews in every playtime range so that each genre is represented by several games, not just one.
- **Filters:** we keep reviews from players who bought the game on Steam and exclude reviews of games received for free and reviews with missing or zero playtime. Early access reviews are flagged and checked separately.
- **Out of scope:** review text / sentiment analysis, prices and sales, individual user profiles. We only look at the recommendation (positive / negative) and playtime.

## 5. Key definitions

- **Positive review:** `voted_up = true`.
- **Playtime at review:** `playtime_at_review`, the hours the author had played when writing the review (not the total playtime, which can keep growing after the review).
- **Relative playtime:** playtime at review ÷ the game's typical playtime. The typical playtime is the **median** `playtime_forever` of all collected reviewers of that game. This makes a 10-hour indie game and a 500-hour strategy game comparable: a value of 1.0 means "played as long as a typical player".
- **Sweet spot:** the relative playtime at which the share of positive reviews is highest.

## 6. Methodology

### RQ1: Playtime and positivity across all games

1. Get a Steam API key and collect reviews for the selected games.
2. Clean the data and compute relative playtime for every review.
3. Group reviews into relative-playtime bins (log-scaled, since playtime is very skewed) and calculate the share of positive reviews per bin.
4. Plot the share of positive reviews over relative playtime (all games together).
5. Find the sweet spot and check whether reviews get more negative again at very high playtimes.

Possible statistical check: a logistic regression (`statsmodels`) of `voted_up` on log relative playtime with a quadratic / spline term, with game as a control. A significant negative curvature supports a drop after the peak. Confidence intervals for the sweet spot are estimated with bootstrapping.

### RQ2: Differences between genres

1. Assign each game to its genre using Steam store data (games with several genres are assigned to their first listed genre).
2. Repeat the RQ1 analysis separately for each genre.
3. Compare the curves: where is the sweet spot in each genre?
4. Check in which genres the share drops at high playtimes and in which it doesn't.
5. Make sure the differences between genres are real and not just noise: add a genre × playtime interaction to the regression and compare the bootstrapped sweet-spot intervals between genres.

## 7. Possible Tools and workflow

| Step | Purpose | Possible Tool |
|---|---|---|
| Collect | Download reviews and game info from Steam | Steam Web API, `requests` |
| Store | Keep the data in one local database | SQLite (SQL) |
| Process | Clean the data and compute relative playtime | `pandas` |
| Analyze | Find the sweet spot and check it statistically | `statsmodels` |
| Visualize | Plots comparing all games and genres | `matplotlib` |

Everything is written in Python and SQL in Jupyter notebooks and shared via this GitHub repository.

### Planned repository structure

```
├── README.md
├── requirements.txt
├── data/            # local SQLite database (not committed, see .gitignore)
├── notebooks/
│   ├── 01_collect.ipynb
│   ├── 02_clean.ipynb
│   ├── 03_rq1_analysis.ipynb
│   └── 04_rq2_genres.ipynb
└── figures/         # exported plots
```

The API key is kept in a local `.env` file and is never committed.

## 8. Expected challenges and limitations

- **Selection bias:** only players who write a review are included, and unhappy players may be more likely to write one.
- **Few reviews at very high playtimes:** the last bins can be small, so the drop after the sweet spot must be checked carefully (bootstrapping, minimum bin size).
- **Typical playtime from reviewers:** the median is computed from reviewers, not from all owners of the game.
- **Multi-genre games:** using only the first listed genre simplifies the genre assignment.
- **Review bombing and updates:** sudden waves of negative reviews (e.g. after a controversial patch) can distort the curve. We can check this using review timestamps.
- **Rate limits:** large games have hundreds of thousands of reviews, so collection may take time.
