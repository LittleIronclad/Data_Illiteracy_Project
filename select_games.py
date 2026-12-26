import sqlite3
import requests
import time
import json
import math
import statistics

GENRES = ["Survival", "Simulation", "RPG", "Strategy", "Shooter", "Arcade"] 
GAMES_PER_GENRE = 50
TOP_TAGS = 5  
MIN_REVIEWS = 2000   
BASE_REVIEWS = 1000 # they are used to calculate the median playtime

BUCKETS = [0, 1/16, 1/8, 1/4, 1/2, 1, 2, 4, 8, 16, math.inf]
BUCKET_NAMES = ["0-1/16", "1/16-1/8", "1/8-1/4", "1/4-1/2", "1/2-1",
                "1-2", "2-4", "4-8", "8-16", "16+"]
REVIEWS_URL = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"

# Games Table: one row per game
# genre_lists: one row per (game, genre)
# review table: one row per review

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

last_request = {}

def get_json(url, params, pause):
    """General method to get request from a url with given params"""
    server = url.split("/")[2]
    for _ in range(6):

        # waiting mechanism so we send the request multiple times if it failed the first few 
        wait = pause - (time.time() - last_request.get(server, 0))
        if wait > 0:
            time.sleep(wait)
        last_request[server] = time.time()

        try:
            response = requests.get(url, params=params, timeout=30,
                                    headers={"User-Agent": "university research project"})
        except requests.RequestException:
            #time.sleep()
            print("There was a problem with the Request")
            continue
        
        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                print("Value Error")
                return None
        
        if response.status_code in (403, 429, 500, 502, 503, 504):
            print(f"Error! server answered {response.status_code}")
            continue
        # if there is any other error we throw an exception
        response.raise_for_status()              
    raise RuntimeError(f"giving up on {url}")



def store_details(appid):
    """Gets game details"""
    for _ in range(3):
        data = get_json("https://store.steampowered.com/api/appdetails",
                        {"appids": appid, "l": "english", "cc": "us"}, pause=1.6)
        if data:
            entry = data.get(str(appid), {})
            return entry.get("data") if entry.get("success") else None
        time.sleep(60)
    return None


def steamspy(params):
    """Send request to SteamSpy which only allows about 1 request per second"""
    return get_json("https://steamspy.com/api.php", params, pause=1.1) or {}

def select_games():
    """This function picks out the most popular games of each genre measured by amount of reviews"""

    con = open_db()
    for genre in GENRES:
        amount = con.execute(f"SELECT COUNT(*) FROM genre_list WHERE genre = {genre}").fetchone()[0]
        if amount >= GAMES_PER_GENRE: # if we found enough games in the genre already we do not need to gather more
            print(f"{genre} already has enough games")
            continue

        # failsafe if the script is stopped during execution we delete all games from this genre in genre_list
        con.execute(f"DELETE FROM genre_lists WHERE genre = {genre}")

        print(f"\n{genre}")

        # request candidates for our list and sort them by amount of reviews
        game_candidates = list(steamspy({"request": "tag", "tag": genre}).values())
        game_candidates.sort(key=lambda g: g["positive"] + g["negative"], reverse=True)

        rank = 0
        for game in game_candidates:
            appid = int(game["appid"])
            review_count = game["positive"] + ["negative"]
            
            # check 1: if game has enough reviews 
            if review_count < MIN_REVIEWS:
                break

            tags = steamspy({"request": "appdetails", "appid": appid}).get("tags") or {}
            
            # check 2: genre is among the TOP_TAGS of the game
            tags = sorted(tags, key=tags.get, reverse=True) if isinstance(tags, dict) else []
            if genre not in tags[:TOP_TAGS]:
                continue

            # check 3: a real game (not DLC/soundtrack)
            details = store_details(appid)
            if not details or details.get("type") != "game":
                continue

            # when all checks are passed the game is saved into games and genre_lists (once, even if it is in several genres) and its rank.
            categories = [c["description"] for c in details.get("categories", [])]
            con.execute("INSERT OR IGNORE INTO games (appid, name, release_date, review_count, tags, "
                        "is_singleplayer, is_multiplayer) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (appid, details.get("name"), details["release_date"]["date"], review_count,
                         json.dumps(tags), int("Single-player" in categories),
                         int("Multi-player" in categories)))
            rank += 1
            con.execute("INSERT INTO genre_lists VALUES (?, ?, ?)", (genre, appid, rank))
            con.commit()
            
            print(f"Rank: {rank}, {details.get('name')} ({review_count} reviews)")
            if rank == GAMES_PER_GENRE:
                break
          
        if rank < GAMES_PER_GENRE:
            print(f"!!! only {rank} games found for {genre}")
        


def get_reviews(appid, cursor="*", min_hours=None, max_hours=None):
    """one page (up to 100) of a game's most recent reviews"""
    request = {
        "appid": appid,
        "filter": 1,              
        "languages": ["all"],     
        "review_type": 0,         
        "purchase_type": 1,       
        "num_per_page": 100,
        "cursor": cursor,
    }
    if min_hours is not None:
        request["playtime_min_hours"] = min_hours
    if max_hours is not None:
        request["playtime_max_hours"] = max_hours
    data = get_json(REVIEWS_URL, {"input_json": json.dumps(request)}, pause=1.0) or {}
    data = data.get("response", data)
    return data.get("reviews") or [], data.get("cursor")

def save_reviews(con, appid, reviews, source):
    """saves given reviews in the database"""
    before = con.total_changes
    con.executemany(
        "INSERT OR IGNORE INTO reviews VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [(str(r["recommendationid"]), appid, int(bool(r.get("voted_up"))),
          (r.get("author") or {}).get("playtime_at_review"),
          (r.get("author") or {}).get("playtime_forever"),
          r.get("timestamp_created"), r.get("language"), source)
         for r in reviews])
    con.commit()
    return con.total_changes - before

def collect_game(con, appid):
    """Take 1000 reviews, calculate the median, sort reviews into buckets"""
    
    # using cursor to navigate through the sites and recover after crashing
    cursor = "*"

   
    while True:
        have = con.execute("SELECT COUNT(*) FROM reviews WHERE appid = ? AND source = 'base'",
                            (appid,)).fetchone()[0]
        
        if have >= BASE_REVIEWS:
            break
        reviews, next_cursor = get_reviews(appid, cursor)
        
        save_reviews(con, appid, reviews[:BASE_REVIEWS - have], "base")
        
        if not reviews or not next_cursor or next_cursor == cursor:
            break                                 
        cursor = next_cursor

    playtimes = [row[0] for row in con.execute(
        "SELECT playtime_forever FROM reviews WHERE appid = ? AND source = 'base' "
        "AND playtime_forever IS NOT NULL", (appid,))]

    # calculate the median
    median = statistics.median(playtimes) if playtimes else 0
    
    con.execute("UPDATE games SET median_playtime = ? WHERE appid = ?", (median, appid))
    con.commit()
    
    if median == 0:
        print("no playtime data, skipping buckets")
        return

    # TODO: sort reviews into buckets
    for b in range(len(BUCKETS) - 1):
        pass

if __name__ == "main":
    select_games()