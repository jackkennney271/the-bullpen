from __future__ import annotations

import sqlite3
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"


@dataclass(frozen=True)
class BullpenGame:
    """One team's bullpen usage in a completed game."""

    game_date: str
    innings: float
    pitches: int
    relievers_used: int
    earned_runs: int
    strikeouts: int
    walks: int


def innings_to_outs(innings_pitched: float | None) -> int:
    """Convert MLB innings notation such as 3.2 into total outs."""

    if innings_pitched is None:
        return 0

    text = f"{innings_pitched:.1f}"
    whole, partial = text.split(".")

    outs = int(whole) * 3

    if partial == "1":
        outs += 1
    elif partial == "2":
        outs += 2

    return outs


def create_bullpen_feature_table(
    connection: sqlite3.Connection,
) -> None:
    """Create the pregame bullpen feature table."""

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS game_bullpen_features (
            game_id INTEGER PRIMARY KEY,
            season INTEGER NOT NULL,
            game_date TEXT NOT NULL,

            home_team_id INTEGER NOT NULL,
            away_team_id INTEGER NOT NULL,

            home_bullpen_ip_1d REAL NOT NULL,
            away_bullpen_ip_1d REAL NOT NULL,

            home_bullpen_ip_3d REAL NOT NULL,
            away_bullpen_ip_3d REAL NOT NULL,

            home_bullpen_ip_7d REAL NOT NULL,
            away_bullpen_ip_7d REAL NOT NULL,

            home_bullpen_pitches_1d INTEGER NOT NULL,
            away_bullpen_pitches_1d INTEGER NOT NULL,

            home_bullpen_pitches_3d INTEGER NOT NULL,
            away_bullpen_pitches_3d INTEGER NOT NULL,

            home_bullpen_pitches_7d INTEGER NOT NULL,
            away_bullpen_pitches_7d INTEGER NOT NULL,

            home_relievers_used_1d INTEGER NOT NULL,
            away_relievers_used_1d INTEGER NOT NULL,

            home_relievers_used_3d INTEGER NOT NULL,
            away_relievers_used_3d INTEGER NOT NULL,

            home_bullpen_era_7d REAL,
            away_bullpen_era_7d REAL,

            home_bullpen_k_pct_7d REAL,
            away_bullpen_k_pct_7d REAL,

            home_bullpen_bb_pct_7d REAL,
            away_bullpen_bb_pct_7d REAL,

            home_bullpen_games_last_3d INTEGER NOT NULL,
            away_bullpen_games_last_3d INTEGER NOT NULL,

            home_played_yesterday INTEGER NOT NULL,
            away_played_yesterday INTEGER NOT NULL,

            home_bullpen_fatigue_score REAL NOT NULL,
            away_bullpen_fatigue_score REAL NOT NULL,

            home_won INTEGER NOT NULL,

            FOREIGN KEY (game_id) REFERENCES games(game_id),
            FOREIGN KEY (home_team_id) REFERENCES teams(team_id),
            FOREIGN KEY (away_team_id) REFERENCES teams(team_id)
        )
        """
    )


def load_final_games(
    connection: sqlite3.Connection,
) -> list[sqlite3.Row]:
    """Load final games chronologically."""

    connection.row_factory = sqlite3.Row

    return connection.execute(
        """
        SELECT
            game_id,
            game_date,
            season,
            home_team_id,
            away_team_id,
            home_score,
            away_score
        FROM games
        WHERE status = 'Final'
          AND home_score IS NOT NULL
          AND away_score IS NOT NULL
          AND home_score <> away_score
        ORDER BY
            season,
            game_date,
            game_id
        """
    ).fetchall()


def load_bullpen_totals(
    connection: sqlite3.Connection,
) -> dict[tuple[int, int], BullpenGame]:
    """
    Aggregate all non-starting pitcher appearances by game and team.
    """

    connection.row_factory = sqlite3.Row

    rows = connection.execute(
        """
        SELECT
            p.game_id,
            p.team_id,
            g.game_date,
            SUM(p.innings_pitched) AS innings_pitched,
            SUM(COALESCE(p.pitches_thrown, 0)) AS pitches_thrown,
            COUNT(*) AS relievers_used,
            SUM(COALESCE(p.earned_runs, 0)) AS earned_runs,
            SUM(COALESCE(p.strikeouts, 0)) AS strikeouts,
            SUM(COALESCE(p.walks, 0)) AS walks,
            SUM(COALESCE(p.batters_faced, 0)) AS batters_faced
        FROM pitcher_appearances AS p
        JOIN games AS g
          ON g.game_id = p.game_id
        WHERE p.is_starting_pitcher = 0
        GROUP BY
            p.game_id,
            p.team_id,
            g.game_date
        """
    ).fetchall()

    results: dict[tuple[int, int], BullpenGame] = {}

    for row in rows:
        innings_value = row["innings_pitched"]

        outs = innings_to_outs(
            float(innings_value) if innings_value is not None else None
        )

        results[
            (int(row["game_id"]), int(row["team_id"]))
        ] = BullpenGame(
            game_date=row["game_date"],
            innings=outs / 3.0,
            pitches=int(row["pitches_thrown"] or 0),
            relievers_used=int(row["relievers_used"] or 0),
            earned_runs=int(row["earned_runs"] or 0),
            strikeouts=int(row["strikeouts"] or 0),
            walks=int(row["walks"] or 0),
        )

    return results


def days_between(first_date: str, second_date: str) -> int:
    """Return the number of calendar days between two dates."""

    first = date.fromisoformat(first_date)
    second = date.fromisoformat(second_date)

    return (second - first).days


def games_within_days(
    history: deque[BullpenGame],
    current_date: str,
    days: int,
) -> list[BullpenGame]:
    """Return games played during the previous number of days."""

    return [
        game
        for game in history
        if 1 <= days_between(game.game_date, current_date) <= days
    ]


def sum_innings(games: list[BullpenGame]) -> float:
    return sum(game.innings for game in games)


def sum_pitches(games: list[BullpenGame]) -> int:
    return sum(game.pitches for game in games)


def sum_relievers(games: list[BullpenGame]) -> int:
    return sum(game.relievers_used for game in games)


def bullpen_era(games: list[BullpenGame]) -> float | None:
    innings = sum_innings(games)

    if innings <= 0:
        return None

    earned_runs = sum(game.earned_runs for game in games)
    return earned_runs * 9.0 / innings


def bullpen_k_pct(games: list[BullpenGame]) -> float | None:
    """
    Approximate strikeout rate using:
    strikeouts / (strikeouts + walks + estimated non-K outs).
    """

    strikeouts = sum(game.strikeouts for game in games)
    walks = sum(game.walks for game in games)
    outs = round(sum_innings(games) * 3)

    estimated_batters = strikeouts + walks + outs

    if estimated_batters <= 0:
        return None

    return strikeouts / estimated_batters


def bullpen_bb_pct(games: list[BullpenGame]) -> float | None:
    """Approximate bullpen walk rate."""

    strikeouts = sum(game.strikeouts for game in games)
    walks = sum(game.walks for game in games)
    outs = round(sum_innings(games) * 3)

    estimated_batters = strikeouts + walks + outs

    if estimated_batters <= 0:
        return None

    return walks / estimated_batters


def fatigue_score(
    innings_1d: float,
    innings_3d: float,
    pitches_1d: int,
    pitches_3d: int,
    relievers_1d: int,
    games_3d: int,
) -> float:
    """
    Create a simple bullpen fatigue index.

    Larger values represent heavier recent workload.
    """

    return (
        innings_1d * 2.0
        + innings_3d * 0.75
        + pitches_1d * 0.02
        + pitches_3d * 0.005
        + relievers_1d * 0.5
        + games_3d * 0.25
    )


def calculate_team_features(
    history: deque[BullpenGame],
    current_date: str,
) -> dict[str, float | int | None]:
    """Calculate one team's pregame bullpen features."""

    games_1d = games_within_days(history, current_date, 1)
    games_3d = games_within_days(history, current_date, 3)
    games_7d = games_within_days(history, current_date, 7)

    innings_1d = sum_innings(games_1d)
    innings_3d = sum_innings(games_3d)
    innings_7d = sum_innings(games_7d)

    pitches_1d = sum_pitches(games_1d)
    pitches_3d = sum_pitches(games_3d)
    pitches_7d = sum_pitches(games_7d)

    relievers_1d = sum_relievers(games_1d)
    relievers_3d = sum_relievers(games_3d)

    games_last_3d = len(games_3d)

    return {
        "ip_1d": innings_1d,
        "ip_3d": innings_3d,
        "ip_7d": innings_7d,
        "pitches_1d": pitches_1d,
        "pitches_3d": pitches_3d,
        "pitches_7d": pitches_7d,
        "relievers_1d": relievers_1d,
        "relievers_3d": relievers_3d,
        "era_7d": bullpen_era(games_7d),
        "k_pct_7d": bullpen_k_pct(games_7d),
        "bb_pct_7d": bullpen_bb_pct(games_7d),
        "games_3d": games_last_3d,
        "played_yesterday": int(len(games_1d) > 0),
        "fatigue_score": fatigue_score(
            innings_1d=innings_1d,
            innings_3d=innings_3d,
            pitches_1d=pitches_1d,
            pitches_3d=pitches_3d,
            relievers_1d=relievers_1d,
            games_3d=games_last_3d,
        ),
    }


def insert_game_features(
    connection: sqlite3.Connection,
    game: sqlite3.Row,
    home_features: dict[str, float | int | None],
    away_features: dict[str, float | int | None],
) -> None:
    """Insert bullpen features for one game."""

    home_score = int(game["home_score"])
    away_score = int(game["away_score"])

    connection.execute(
        """
        INSERT INTO game_bullpen_features (
            game_id,
            season,
            game_date,
            home_team_id,
            away_team_id,

            home_bullpen_ip_1d,
            away_bullpen_ip_1d,
            home_bullpen_ip_3d,
            away_bullpen_ip_3d,
            home_bullpen_ip_7d,
            away_bullpen_ip_7d,

            home_bullpen_pitches_1d,
            away_bullpen_pitches_1d,
            home_bullpen_pitches_3d,
            away_bullpen_pitches_3d,
            home_bullpen_pitches_7d,
            away_bullpen_pitches_7d,

            home_relievers_used_1d,
            away_relievers_used_1d,
            home_relievers_used_3d,
            away_relievers_used_3d,

            home_bullpen_era_7d,
            away_bullpen_era_7d,
            home_bullpen_k_pct_7d,
            away_bullpen_k_pct_7d,
            home_bullpen_bb_pct_7d,
            away_bullpen_bb_pct_7d,

            home_bullpen_games_last_3d,
            away_bullpen_games_last_3d,
            home_played_yesterday,
            away_played_yesterday,

            home_bullpen_fatigue_score,
            away_bullpen_fatigue_score,

            home_won
        )
        VALUES (
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?
        )
        """,
        (
            int(game["game_id"]),
            int(game["season"]),
            game["game_date"],
            int(game["home_team_id"]),
            int(game["away_team_id"]),

            home_features["ip_1d"],
            away_features["ip_1d"],
            home_features["ip_3d"],
            away_features["ip_3d"],
            home_features["ip_7d"],
            away_features["ip_7d"],

            home_features["pitches_1d"],
            away_features["pitches_1d"],
            home_features["pitches_3d"],
            away_features["pitches_3d"],
            home_features["pitches_7d"],
            away_features["pitches_7d"],

            home_features["relievers_1d"],
            away_features["relievers_1d"],
            home_features["relievers_3d"],
            away_features["relievers_3d"],

            home_features["era_7d"],
            away_features["era_7d"],
            home_features["k_pct_7d"],
            away_features["k_pct_7d"],
            home_features["bb_pct_7d"],
            away_features["bb_pct_7d"],

            home_features["games_3d"],
            away_features["games_3d"],
            home_features["played_yesterday"],
            away_features["played_yesterday"],

            home_features["fatigue_score"],
            away_features["fatigue_score"],

            int(home_score > away_score),
        ),
    )


def build_bullpen_features() -> None:
    """Build leakage-safe bullpen workload features."""

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DATABASE_PATH}"
        )

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        create_bullpen_feature_table(connection)
        connection.execute("DELETE FROM game_bullpen_features")

        games = load_final_games(connection)
        bullpen_totals = load_bullpen_totals(connection)

        histories: defaultdict[
            int,
            deque[BullpenGame],
        ] = defaultdict(lambda: deque(maxlen=50))

        current_season: int | None = None
        processed = 0
        missing_team_games = 0

        for game in games:
            season = int(game["season"])

            if current_season is None or season != current_season:
                histories.clear()
                current_season = season
                print(f"Building bullpen features for {season}...")

            game_date = game["game_date"]
            home_team_id = int(game["home_team_id"])
            away_team_id = int(game["away_team_id"])

            home_features = calculate_team_features(
                histories[home_team_id],
                game_date,
            )

            away_features = calculate_team_features(
                histories[away_team_id],
                game_date,
            )

            # Save pregame features before adding today's bullpen usage.
            insert_game_features(
                connection=connection,
                game=game,
                home_features=home_features,
                away_features=away_features,
            )

            home_key = (int(game["game_id"]), home_team_id)
            away_key = (int(game["game_id"]), away_team_id)

            home_bullpen = bullpen_totals.get(home_key)
            away_bullpen = bullpen_totals.get(away_key)

            if home_bullpen is not None:
                histories[home_team_id].append(home_bullpen)
            else:
                missing_team_games += 1

            if away_bullpen is not None:
                histories[away_team_id].append(away_bullpen)
            else:
                missing_team_games += 1

            processed += 1

            if processed % 1000 == 0:
                connection.commit()
                print(f"Processed {processed:,} games...")

        connection.commit()

        print()
        print("Bullpen features created successfully.")
        print(f"Games processed: {processed:,}")
        print(
            "Missing team bullpen records: "
            f"{missing_team_games:,}"
        )
        print(f"Database: {DATABASE_PATH}")

    except sqlite3.Error as error:
        connection.rollback()
        print(f"Database error: {error}")
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    build_bullpen_features()