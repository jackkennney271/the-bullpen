from __future__ import annotations

import sqlite3
from collections import defaultdict
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"

INITIAL_RATING = 1500.0
K_FACTOR = 20.0
HOME_FIELD_ADVANTAGE = 24.0
SEASON_CARRYOVER = 0.75


def expected_win_probability(
    team_rating: float,
    opponent_rating: float,
) -> float:
    """Calculate the Elo expected win probability."""

    return 1.0 / (
        1.0 + 10.0 ** ((opponent_rating - team_rating) / 400.0)
    )


def regress_rating_toward_mean(rating: float) -> float:
    """
    Move a team's rating toward 1500 between seasons.

    A 75% carryover means the team retains 75% of its distance
    above or below the league-average rating.
    """

    return (
        INITIAL_RATING
        + SEASON_CARRYOVER * (rating - INITIAL_RATING)
    )


def create_elo_table(connection: sqlite3.Connection) -> None:
    """Create the table used to store pregame and postgame Elo ratings."""

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS game_elo (
            game_id INTEGER PRIMARY KEY,
            season INTEGER NOT NULL,
            game_date TEXT NOT NULL,
            home_team_id INTEGER NOT NULL,
            away_team_id INTEGER NOT NULL,

            home_elo_before REAL NOT NULL,
            away_elo_before REAL NOT NULL,
            home_elo_advantaged REAL NOT NULL,

            home_win_probability REAL NOT NULL,
            away_win_probability REAL NOT NULL,

            home_elo_after REAL NOT NULL,
            away_elo_after REAL NOT NULL,

            elo_difference REAL NOT NULL,
            home_won INTEGER NOT NULL,

            FOREIGN KEY (game_id) REFERENCES games(game_id),
            FOREIGN KEY (home_team_id) REFERENCES teams(team_id),
            FOREIGN KEY (away_team_id) REFERENCES teams(team_id)
        )
        """
    )


def load_completed_games(
    connection: sqlite3.Connection,
) -> list[sqlite3.Row]:
    """Load completed games in chronological order."""

    connection.row_factory = sqlite3.Row

    cursor = connection.execute(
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
        ORDER BY
            season,
            game_date,
            game_id
        """
    )

    return cursor.fetchall()


def build_elo_ratings() -> None:
    """Calculate pregame and postgame Elo ratings for every final game."""

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DATABASE_PATH}"
        )

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        create_elo_table(connection)

        # Rebuild the table from scratch so rerunning the script
        # always produces the same results.
        connection.execute("DELETE FROM game_elo")

        games = load_completed_games(connection)

        if not games:
            print("No completed games were found.")
            return

        ratings: defaultdict[int, float] = defaultdict(
            lambda: INITIAL_RATING
        )

        current_season: int | None = None
        processed = 0

        for game in games:
            season = int(game["season"])

            # Apply offseason regression when a new season begins.
            if current_season is not None and season != current_season:
                for team_id in list(ratings):
                    ratings[team_id] = regress_rating_toward_mean(
                        ratings[team_id]
                    )

            current_season = season

            game_id = int(game["game_id"])
            home_team_id = int(game["home_team_id"])
            away_team_id = int(game["away_team_id"])

            home_score = int(game["home_score"])
            away_score = int(game["away_score"])

            home_elo_before = ratings[home_team_id]
            away_elo_before = ratings[away_team_id]

            # Home advantage is added only when calculating probability.
            home_elo_advantaged = (
                home_elo_before + HOME_FIELD_ADVANTAGE
            )

            home_probability = expected_win_probability(
                home_elo_advantaged,
                away_elo_before,
            )

            away_probability = 1.0 - home_probability

            if home_score > away_score:
                home_result = 1.0
                home_won = 1
            elif home_score < away_score:
                home_result = 0.0
                home_won = 0
            else:
                home_result = 0.5
                home_won = 0

            rating_change = K_FACTOR * (
                home_result - home_probability
            )

            home_elo_after = home_elo_before + rating_change
            away_elo_after = away_elo_before - rating_change

            ratings[home_team_id] = home_elo_after
            ratings[away_team_id] = away_elo_after

            connection.execute(
                """
                INSERT INTO game_elo (
                    game_id,
                    season,
                    game_date,
                    home_team_id,
                    away_team_id,
                    home_elo_before,
                    away_elo_before,
                    home_elo_advantaged,
                    home_win_probability,
                    away_win_probability,
                    home_elo_after,
                    away_elo_after,
                    elo_difference,
                    home_won
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    game_id,
                    season,
                    game["game_date"],
                    home_team_id,
                    away_team_id,
                    home_elo_before,
                    away_elo_before,
                    home_elo_advantaged,
                    home_probability,
                    away_probability,
                    home_elo_after,
                    away_elo_after,
                    home_elo_before - away_elo_before,
                    home_won,
                ),
            )

            processed += 1

        connection.commit()

        print("Elo ratings created successfully.")
        print(f"Games processed: {processed}")
        print(f"Database: {DATABASE_PATH}")

        print("\nCurrent team ratings:")

        team_rows = connection.execute(
            """
            SELECT team_id, abbreviation, name
            FROM teams
            ORDER BY name
            """
        ).fetchall()

        current_ratings = []

        for team in team_rows:
            team_id = int(team["team_id"])

            current_ratings.append(
                (
                    ratings[team_id],
                    team["abbreviation"],
                    team["name"],
                )
            )

        for rating, abbreviation, name in sorted(
            current_ratings,
            reverse=True,
        ):
            print(f"{abbreviation:>3}  {rating:7.1f}  {name}")

    except sqlite3.Error as error:
        connection.rollback()
        print(f"Database error: {error}")
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    build_elo_ratings()