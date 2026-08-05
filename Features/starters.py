from __future__ import annotations

import sqlite3
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"

RECENT_STARTS_WINDOW = 5


@dataclass(frozen=True)
class PitcherStart:
    """One completed starting-pitcher appearance."""

    game_date: str
    outs_recorded: int
    earned_runs: int
    hits_allowed: int
    walks: int
    strikeouts: int
    home_runs_allowed: int
    pitches_thrown: int
    batters_faced: int


def innings_to_outs(innings_pitched: float | None) -> int:
    """
    Convert MLB innings notation into outs.

    Examples:
    5.0 -> 15 outs
    5.1 -> 16 outs
    5.2 -> 17 outs
    """

    if innings_pitched is None:
        return 0

    innings_text = f"{innings_pitched:.1f}"
    whole, partial = innings_text.split(".")

    outs = int(whole) * 3

    if partial == "1":
        outs += 1
    elif partial == "2":
        outs += 2

    return outs


def create_starter_feature_table(
    connection: sqlite3.Connection,
) -> None:
    """Create the table containing pregame starter features."""

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS game_starter_features (
            game_id INTEGER PRIMARY KEY,
            season INTEGER NOT NULL,
            game_date TEXT NOT NULL,

            home_team_id INTEGER NOT NULL,
            away_team_id INTEGER NOT NULL,

            home_starter_id INTEGER,
            away_starter_id INTEGER,

            home_prior_starts INTEGER NOT NULL,
            away_prior_starts INTEGER NOT NULL,

            home_starter_era_5 REAL,
            away_starter_era_5 REAL,

            home_starter_whip_5 REAL,
            away_starter_whip_5 REAL,

            home_starter_k_pct_5 REAL,
            away_starter_k_pct_5 REAL,

            home_starter_bb_pct_5 REAL,
            away_starter_bb_pct_5 REAL,

            home_starter_hr_per_9_5 REAL,
            away_starter_hr_per_9_5 REAL,

            home_starter_ip_per_start_5 REAL,
            away_starter_ip_per_start_5 REAL,

            home_starter_pitches_avg_5 REAL,
            away_starter_pitches_avg_5 REAL,

            home_starter_days_rest INTEGER,
            away_starter_days_rest INTEGER,

            home_starter_missing INTEGER NOT NULL,
            away_starter_missing INTEGER NOT NULL,

            home_won INTEGER NOT NULL,

            FOREIGN KEY (game_id) REFERENCES games(game_id),
            FOREIGN KEY (home_starter_id) REFERENCES players(player_id),
            FOREIGN KEY (away_starter_id) REFERENCES players(player_id)
        )
        """
    )


def load_games_with_starters(
    connection: sqlite3.Connection,
) -> list[sqlite3.Row]:
    """Load final games and each team's actual starter."""

    connection.row_factory = sqlite3.Row

    return connection.execute(
        """
        SELECT
            g.game_id,
            g.game_date,
            g.season,
            g.home_team_id,
            g.away_team_id,
            g.home_score,
            g.away_score,
            g.home_starting_pitcher_id,
            g.away_starting_pitcher_id
        FROM games AS g
        WHERE g.status = 'Final'
          AND g.home_score IS NOT NULL
          AND g.away_score IS NOT NULL
          AND g.home_score <> g.away_score
        ORDER BY
            g.season,
            g.game_date,
            g.game_id
        """
    ).fetchall()


def load_starting_appearances(
    connection: sqlite3.Connection,
) -> dict[tuple[int, int], sqlite3.Row]:
    """Map each game and pitcher to the official starter appearance."""

    connection.row_factory = sqlite3.Row

    rows = connection.execute(
        """
        SELECT
            game_id,
            player_id,
            innings_pitched,
            hits_allowed,
            earned_runs,
            walks,
            strikeouts,
            home_runs_allowed,
            pitches_thrown,
            batters_faced
        FROM pitcher_appearances
        WHERE is_starting_pitcher = 1
        """
    ).fetchall()

    return {
        (int(row["game_id"]), int(row["player_id"])): row
        for row in rows
    }


def safe_int(value: object) -> int:
    """Return an integer while safely handling missing values."""

    if value is None:
        return 0

    return int(value)


def calculate_recent_features(
    history: deque[PitcherStart],
) -> dict[str, float | None]:
    """Calculate statistics from the pitcher's last five starts."""

    recent = list(history)[-RECENT_STARTS_WINDOW:]

    if not recent:
        return {
            "era": None,
            "whip": None,
            "k_pct": None,
            "bb_pct": None,
            "hr_per_9": None,
            "ip_per_start": None,
            "pitches_avg": None,
        }

    outs = sum(start.outs_recorded for start in recent)
    innings = outs / 3.0

    earned_runs = sum(start.earned_runs for start in recent)
    hits = sum(start.hits_allowed for start in recent)
    walks = sum(start.walks for start in recent)
    strikeouts = sum(start.strikeouts for start in recent)
    home_runs = sum(start.home_runs_allowed for start in recent)
    batters_faced = sum(start.batters_faced for start in recent)
    pitches = sum(start.pitches_thrown for start in recent)

    era = None
    whip = None
    hr_per_9 = None

    if innings > 0:
        era = earned_runs * 9.0 / innings
        whip = (hits + walks) / innings
        hr_per_9 = home_runs * 9.0 / innings

    k_pct = None
    bb_pct = None

    if batters_faced > 0:
        k_pct = strikeouts / batters_faced
        bb_pct = walks / batters_faced

    return {
        "era": era,
        "whip": whip,
        "k_pct": k_pct,
        "bb_pct": bb_pct,
        "hr_per_9": hr_per_9,
        "ip_per_start": innings / len(recent),
        "pitches_avg": pitches / len(recent),
    }


def calculate_days_rest(
    history: deque[PitcherStart],
    current_game_date: str,
) -> int | None:
    """Calculate calendar days since the pitcher's previous start."""

    if not history:
        return None

    previous_date = date.fromisoformat(history[-1].game_date)
    current_date = date.fromisoformat(current_game_date)

    return (current_date - previous_date).days


def create_start_record(
    game_date: str,
    appearance: sqlite3.Row,
) -> PitcherStart:
    """Convert one database appearance into a history record."""

    return PitcherStart(
        game_date=game_date,
        outs_recorded=innings_to_outs(
            appearance["innings_pitched"]
        ),
        earned_runs=safe_int(appearance["earned_runs"]),
        hits_allowed=safe_int(appearance["hits_allowed"]),
        walks=safe_int(appearance["walks"]),
        strikeouts=safe_int(appearance["strikeouts"]),
        home_runs_allowed=safe_int(
            appearance["home_runs_allowed"]
        ),
        pitches_thrown=safe_int(appearance["pitches_thrown"]),
        batters_faced=safe_int(appearance["batters_faced"]),
    )


def insert_game_features(
    connection: sqlite3.Connection,
    game: sqlite3.Row,
    home_history: deque[PitcherStart],
    away_history: deque[PitcherStart],
) -> None:
    """Insert pregame starting-pitcher features for one game."""

    home_features = calculate_recent_features(home_history)
    away_features = calculate_recent_features(away_history)

    home_score = int(game["home_score"])
    away_score = int(game["away_score"])

    connection.execute(
        """
        INSERT INTO game_starter_features (
            game_id,
            season,
            game_date,
            home_team_id,
            away_team_id,
            home_starter_id,
            away_starter_id,
            home_prior_starts,
            away_prior_starts,
            home_starter_era_5,
            away_starter_era_5,
            home_starter_whip_5,
            away_starter_whip_5,
            home_starter_k_pct_5,
            away_starter_k_pct_5,
            home_starter_bb_pct_5,
            away_starter_bb_pct_5,
            home_starter_hr_per_9_5,
            away_starter_hr_per_9_5,
            home_starter_ip_per_start_5,
            away_starter_ip_per_start_5,
            home_starter_pitches_avg_5,
            away_starter_pitches_avg_5,
            home_starter_days_rest,
            away_starter_days_rest,
            home_starter_missing,
            away_starter_missing,
            home_won
        )
        VALUES (
            ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?
        )
        """,
        (
            int(game["game_id"]),
            int(game["season"]),
            game["game_date"],
            int(game["home_team_id"]),
            int(game["away_team_id"]),
            game["home_starting_pitcher_id"],
            game["away_starting_pitcher_id"],

            len(home_history),
            len(away_history),

            home_features["era"],
            away_features["era"],
            home_features["whip"],
            away_features["whip"],
            home_features["k_pct"],
            away_features["k_pct"],
            home_features["bb_pct"],
            away_features["bb_pct"],
            home_features["hr_per_9"],
            away_features["hr_per_9"],
            home_features["ip_per_start"],
            away_features["ip_per_start"],
            home_features["pitches_avg"],
            away_features["pitches_avg"],

            calculate_days_rest(
                home_history,
                game["game_date"],
            ),
            calculate_days_rest(
                away_history,
                game["game_date"],
            ),

            int(game["home_starting_pitcher_id"] is None),
            int(game["away_starting_pitcher_id"] is None),

            int(home_score > away_score),
        ),
    )


def build_starter_features() -> None:
    """Build leakage-safe starting-pitcher features."""

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DATABASE_PATH}"
        )

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        create_starter_feature_table(connection)
        connection.execute("DELETE FROM game_starter_features")

        games = load_games_with_starters(connection)
        appearances = load_starting_appearances(connection)

        pitcher_histories: defaultdict[
            int,
            deque[PitcherStart],
        ] = defaultdict(lambda: deque(maxlen=50))

        current_season: int | None = None
        processed = 0
        missing_appearances = 0

        for game in games:
            season = int(game["season"])

            if current_season is None or season != current_season:
                pitcher_histories.clear()
                current_season = season
                print(f"Building starter features for {season}...")

            home_starter_id = game["home_starting_pitcher_id"]
            away_starter_id = game["away_starting_pitcher_id"]

            home_history = (
                pitcher_histories[int(home_starter_id)]
                if home_starter_id is not None
                else deque()
            )

            away_history = (
                pitcher_histories[int(away_starter_id)]
                if away_starter_id is not None
                else deque()
            )

            # Features are inserted before today's start is added.
            insert_game_features(
                connection,
                game,
                home_history,
                away_history,
            )

            if home_starter_id is not None:
                home_key = (
                    int(game["game_id"]),
                    int(home_starter_id),
                )

                home_appearance = appearances.get(home_key)

                if home_appearance is not None:
                    pitcher_histories[int(home_starter_id)].append(
                        create_start_record(
                            game["game_date"],
                            home_appearance,
                        )
                    )
                else:
                    missing_appearances += 1

            if away_starter_id is not None:
                away_key = (
                    int(game["game_id"]),
                    int(away_starter_id),
                )

                away_appearance = appearances.get(away_key)

                if away_appearance is not None:
                    pitcher_histories[int(away_starter_id)].append(
                        create_start_record(
                            game["game_date"],
                            away_appearance,
                        )
                    )
                else:
                    missing_appearances += 1

            processed += 1

            if processed % 1000 == 0:
                connection.commit()
                print(f"Processed {processed:,} games...")

        connection.commit()

        print()
        print("Starting-pitcher features created successfully.")
        print(f"Games processed: {processed:,}")
        print(
            "Missing starter appearances: "
            f"{missing_appearances:,}"
        )
        print(f"Database: {DATABASE_PATH}")

    except sqlite3.Error as error:
        connection.rollback()
        print(f"Database error: {error}")
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    build_starter_features()