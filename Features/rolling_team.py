from __future__ import annotations

import sqlite3
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"

WINDOWS = (7, 14, 30)


@dataclass(frozen=True)
class TeamGame:
    """One completed game from a team's perspective."""

    won: int
    runs_scored: int
    runs_allowed: int
    was_home: int


def create_rolling_table(connection: sqlite3.Connection) -> None:
    """Create the table that stores pregame rolling team features."""

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS game_rolling_team (
            game_id INTEGER PRIMARY KEY,
            season INTEGER NOT NULL,
            game_date TEXT NOT NULL,
            home_team_id INTEGER NOT NULL,
            away_team_id INTEGER NOT NULL,

            home_games_played_before INTEGER NOT NULL,
            away_games_played_before INTEGER NOT NULL,

            home_win_pct_7 REAL,
            away_win_pct_7 REAL,
            home_runs_scored_avg_7 REAL,
            away_runs_scored_avg_7 REAL,
            home_runs_allowed_avg_7 REAL,
            away_runs_allowed_avg_7 REAL,
            home_run_diff_avg_7 REAL,
            away_run_diff_avg_7 REAL,

            home_win_pct_14 REAL,
            away_win_pct_14 REAL,
            home_runs_scored_avg_14 REAL,
            away_runs_scored_avg_14 REAL,
            home_runs_allowed_avg_14 REAL,
            away_runs_allowed_avg_14 REAL,
            home_run_diff_avg_14 REAL,
            away_run_diff_avg_14 REAL,

            home_win_pct_30 REAL,
            away_win_pct_30 REAL,
            home_runs_scored_avg_30 REAL,
            away_runs_scored_avg_30 REAL,
            home_runs_allowed_avg_30 REAL,
            away_runs_allowed_avg_30 REAL,
            home_run_diff_avg_30 REAL,
            away_run_diff_avg_30 REAL,

            home_home_win_pct REAL,
            away_road_win_pct REAL,

            home_current_streak INTEGER NOT NULL,
            away_current_streak INTEGER NOT NULL,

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
    """Load completed games in chronological order."""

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


def average(values: list[int]) -> float | None:
    """Return the mean or None when no observations are available."""

    if not values:
        return None

    return sum(values) / len(values)


def calculate_window_stats(
    history: deque[TeamGame],
    window: int,
) -> dict[str, float | None]:
    """Calculate statistics from the team's most recent games."""

    recent_games = list(history)[-window:]

    if not recent_games:
        return {
            "win_pct": None,
            "runs_scored_avg": None,
            "runs_allowed_avg": None,
            "run_diff_avg": None,
        }

    wins = [game.won for game in recent_games]
    runs_scored = [game.runs_scored for game in recent_games]
    runs_allowed = [game.runs_allowed for game in recent_games]

    run_differentials = [
        game.runs_scored - game.runs_allowed
        for game in recent_games
    ]

    return {
        "win_pct": average(wins),
        "runs_scored_avg": average(runs_scored),
        "runs_allowed_avg": average(runs_allowed),
        "run_diff_avg": average(run_differentials),
    }


def calculate_split_win_pct(
    history: deque[TeamGame],
    home_games: bool,
) -> float | None:
    """Calculate season-to-date home or road win percentage."""

    target_value = 1 if home_games else 0

    selected_games = [
        game
        for game in history
        if game.was_home == target_value
    ]

    if not selected_games:
        return None

    return sum(game.won for game in selected_games) / len(selected_games)


def calculate_streak(history: deque[TeamGame]) -> int:
    """
    Return the current streak before the next game.

    Positive values represent winning streaks.
    Negative values represent losing streaks.
    """

    if not history:
        return 0

    latest_result = history[-1].won
    streak_length = 0

    for game in reversed(history):
        if game.won != latest_result:
            break

        streak_length += 1

    return streak_length if latest_result == 1 else -streak_length


def insert_game_features(
    connection: sqlite3.Connection,
    game: sqlite3.Row,
    home_history: deque[TeamGame],
    away_history: deque[TeamGame],
) -> None:
    """Insert pregame rolling features for one game."""

    home_window_stats = {
        window: calculate_window_stats(home_history, window)
        for window in WINDOWS
    }

    away_window_stats = {
        window: calculate_window_stats(away_history, window)
        for window in WINDOWS
    }

    home_score = int(game["home_score"])
    away_score = int(game["away_score"])
    home_won = int(home_score > away_score)

    connection.execute(
        """
        INSERT INTO game_rolling_team (
            game_id,
            season,
            game_date,
            home_team_id,
            away_team_id,

            home_games_played_before,
            away_games_played_before,

            home_win_pct_7,
            away_win_pct_7,
            home_runs_scored_avg_7,
            away_runs_scored_avg_7,
            home_runs_allowed_avg_7,
            away_runs_allowed_avg_7,
            home_run_diff_avg_7,
            away_run_diff_avg_7,

            home_win_pct_14,
            away_win_pct_14,
            home_runs_scored_avg_14,
            away_runs_scored_avg_14,
            home_runs_allowed_avg_14,
            away_runs_allowed_avg_14,
            home_run_diff_avg_14,
            away_run_diff_avg_14,

            home_win_pct_30,
            away_win_pct_30,
            home_runs_scored_avg_30,
            away_runs_scored_avg_30,
            home_runs_allowed_avg_30,
            away_runs_allowed_avg_30,
            home_run_diff_avg_30,
            away_run_diff_avg_30,

            home_home_win_pct,
            away_road_win_pct,

            home_current_streak,
            away_current_streak,

            home_won
        )
        VALUES (
            ?, ?, ?, ?, ?,
            ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?,
            ?, ?,
            ?
        )
        """,
        (
            int(game["game_id"]),
            int(game["season"]),
            game["game_date"],
            int(game["home_team_id"]),
            int(game["away_team_id"]),

            len(home_history),
            len(away_history),

            home_window_stats[7]["win_pct"],
            away_window_stats[7]["win_pct"],
            home_window_stats[7]["runs_scored_avg"],
            away_window_stats[7]["runs_scored_avg"],
            home_window_stats[7]["runs_allowed_avg"],
            away_window_stats[7]["runs_allowed_avg"],
            home_window_stats[7]["run_diff_avg"],
            away_window_stats[7]["run_diff_avg"],

            home_window_stats[14]["win_pct"],
            away_window_stats[14]["win_pct"],
            home_window_stats[14]["runs_scored_avg"],
            away_window_stats[14]["runs_scored_avg"],
            home_window_stats[14]["runs_allowed_avg"],
            away_window_stats[14]["runs_allowed_avg"],
            home_window_stats[14]["run_diff_avg"],
            away_window_stats[14]["run_diff_avg"],

            home_window_stats[30]["win_pct"],
            away_window_stats[30]["win_pct"],
            home_window_stats[30]["runs_scored_avg"],
            away_window_stats[30]["runs_scored_avg"],
            home_window_stats[30]["runs_allowed_avg"],
            away_window_stats[30]["runs_allowed_avg"],
            home_window_stats[30]["run_diff_avg"],
            away_window_stats[30]["run_diff_avg"],

            calculate_split_win_pct(
                home_history,
                home_games=True,
            ),
            calculate_split_win_pct(
                away_history,
                home_games=False,
            ),

            calculate_streak(home_history),
            calculate_streak(away_history),

            home_won,
        ),
    )


def build_rolling_team_features() -> None:
    """Build pregame rolling team statistics for every completed game."""

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DATABASE_PATH}"
        )

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        create_rolling_table(connection)
        connection.execute("DELETE FROM game_rolling_team")

        games = load_final_games(connection)

        if not games:
            print("No completed games were found.")
            return

        # Each team's history is reset at the start of every season.
        team_histories: defaultdict[
            int,
            deque[TeamGame],
        ] = defaultdict(lambda: deque(maxlen=200))

        current_season: int | None = None
        processed = 0

        for game in games:
            season = int(game["season"])

            if current_season is None or season != current_season:
                team_histories.clear()
                current_season = season
                print(f"Building rolling statistics for {season}...")

            home_team_id = int(game["home_team_id"])
            away_team_id = int(game["away_team_id"])

            home_history = team_histories[home_team_id]
            away_history = team_histories[away_team_id]

            # Save features before adding the current result.
            insert_game_features(
                connection=connection,
                game=game,
                home_history=home_history,
                away_history=away_history,
            )

            home_score = int(game["home_score"])
            away_score = int(game["away_score"])

            home_history.append(
                TeamGame(
                    won=int(home_score > away_score),
                    runs_scored=home_score,
                    runs_allowed=away_score,
                    was_home=1,
                )
            )

            away_history.append(
                TeamGame(
                    won=int(away_score > home_score),
                    runs_scored=away_score,
                    runs_allowed=home_score,
                    was_home=0,
                )
            )

            processed += 1

            if processed % 1000 == 0:
                connection.commit()
                print(f"Processed {processed:,} games...")

        connection.commit()

        print()
        print("Rolling team statistics created successfully.")
        print(f"Games processed: {processed:,}")
        print(f"Database: {DATABASE_PATH}")

    except sqlite3.Error as error:
        connection.rollback()
        print(f"Database error: {error}")
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    build_rolling_team_features()