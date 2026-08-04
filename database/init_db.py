from pathlib import Path
import sqlite3


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"


def create_database() -> None:
    """Create The Bullpen database and its initial tables."""

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS teams (
                team_id INTEGER PRIMARY KEY,
                abbreviation TEXT NOT NULL,
                name TEXT NOT NULL,
                league TEXT,
                division TEXT
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS players (
                player_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                primary_position TEXT,
                bats TEXT,
                throws TEXT
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS games (
                game_id INTEGER PRIMARY KEY,
                game_date TEXT NOT NULL,
                season INTEGER NOT NULL,
                status TEXT,
                home_team_id INTEGER NOT NULL,
                away_team_id INTEGER NOT NULL,
                home_score INTEGER,
                away_score INTEGER,
                venue_name TEXT,
                home_starting_pitcher_id INTEGER,
                away_starting_pitcher_id INTEGER,
                FOREIGN KEY (home_team_id) REFERENCES teams(team_id),
                FOREIGN KEY (away_team_id) REFERENCES teams(team_id),
                FOREIGN KEY (home_starting_pitcher_id) REFERENCES players(player_id),
                FOREIGN KEY (away_starting_pitcher_id) REFERENCES players(player_id)
            )
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS pitcher_appearances (
                appearance_id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id INTEGER NOT NULL,
                player_id INTEGER NOT NULL,
                team_id INTEGER NOT NULL,
                is_starting_pitcher INTEGER NOT NULL DEFAULT 0,
                innings_pitched REAL,
                hits_allowed INTEGER,
                runs_allowed INTEGER,
                earned_runs INTEGER,
                walks INTEGER,
                strikeouts INTEGER,
                home_runs_allowed INTEGER,
                pitches_thrown INTEGER,
                batters_faced INTEGER,
                FOREIGN KEY (game_id) REFERENCES games(game_id),
                FOREIGN KEY (player_id) REFERENCES players(player_id),
                FOREIGN KEY (team_id) REFERENCES teams(team_id),
                UNIQUE (game_id, player_id)
            )
            """
        )

        connection.commit()

        print("The Bullpen database was created successfully.")
        print(f"Database location: {DATABASE_PATH}")

    except sqlite3.Error as error:
        print(f"Database error: {error}")
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    create_database()