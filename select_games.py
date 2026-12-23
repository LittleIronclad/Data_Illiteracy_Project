import sqlite3


GENRES = ["Survival", "Simulation", "RPG", "Strategy", "Shooter", "Arcade"] 
GAMES_PER_GENRE = 50
TOP_TAGS = 5  
MIN_REVIEWS = 2000   

# Games Table: one row per game
# genre_lists: one row per game

def open_db():
    con = sqlite3.connect("steam_reviews.db")
    con.executescript("""
        -- one row per game
        CREATE TABLE IF NOT EXISTS games (
            appid           INTEGER PRIMARY KEY,
            name            TEXT,
            release_date    TEXT,
            review_count    INTEGER,   -- positive + negative (SteamSpy), used for the ranking
            tags            TEXT,      -- JSON list of all community tags, most voted first
            is_singleplayer INTEGER,   -- from Steam's store categories
            is_multiplayer  INTEGER,
            median_playtime REAL,      -- minutes, median playtime_forever of the base reviews
            done            INTEGER DEFAULT 0   -- 1 = reviews completely collected
        );
        -- which game is in which top-50 list (a game can be in several lists)
        CREATE TABLE IF NOT EXISTS genre_lists (
            genre TEXT, appid INTEGER, rank INTEGER,
            PRIMARY KEY (genre, appid)
        );
        -- one row per review (the review text is not stored)
        CREATE TABLE IF NOT EXISTS reviews (
            recommendationid   TEXT PRIMARY KEY,   -- unique: prevents duplicates
            appid              INTEGER,
            voted_up           INTEGER,   -- 1 = positive, 0 = negative
            playtime_at_review INTEGER,   -- minutes
            playtime_forever   INTEGER,   -- minutes
            timestamp_created  INTEGER,   -- unix time
            language           TEXT,
            source             TEXT       -- 'base' = most recent reviews, 'topup' = bucket filling
        );
    """)
    return con
