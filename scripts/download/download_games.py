from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"

SCHEDULE_URL = "https://statsapi.mlb.com/api/v1/schedule"


def create_session() -> requests.Session:
    """Create an HTTP session that retries temporary connection failures."""

    retry_policy = Retry(
        total=5,
        connect=5,
        read=5,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )

    adapter = HTTPAdapter(max_retries=retry_policy)

    session = requests.Session()
    session.mount("https://", adapter)
    session.headers.update(
        {
            "User-Agent": "The-Bullpen/0.1",
            "Accept": "application/json",
        }
    )

    return session


def validate_date(value: str) -> str:
    """Confirm that a date uses YYYY-MM-DD format."""

    try:
        date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"Invalid date: {value}. Use YYYY-MM-DD."
        ) from error

    return value


def download_schedule(
    session: requests.Session,
    start_date: str,
    end_date: str,
) -> list[dict[str, Any]]:
    """Download MLB regular-season games for the selected date range."""

    response = session.get(
        SCHEDULE_URL,
        params={
            "sportId": 1,
            "gameType": "R",
            "startDate": start_date,
            "endDate": end_date,
            "hydrate": "venue,probablePitcher",
        },
        timeout=60,
    )

    response.raise_for_status()
    payload = response.json()

    games: list[dict[str, Any]] = []

    for schedule_date in payload.get("dates", []):
        games.extend(schedule_date.get("games", []))

    return games


def safe_score(team_data: dict[str, Any]) -> int | None:
    """Return a score when present, otherwise None."""

    score = team_data.get("score")

    if score is None:
        return None

    return int(score)


def save_games(games: list[dict[str, Any]]) -> tuple[int, int]:
    """Insert or update games in the SQLite database."""

    connection = sqlite3.connect(DATABASE_PATH)

    inserted_or_updated = 0
    skipped = 0

    try:
        cursor = connection.cursor()

        for game in games:
            teams = game.get("teams", {})
            home = teams.get("home", {})
            away = teams.get("away", {})

            home_team = home.get("team", {})
            away_team = away.get("team", {})

            home_team_id = home_team.get("id")
            away_team_id = away_team.get("id")

            if home_team_id is None or away_team_id is None:
                skipped += 1
                continue

            game_date = game.get("officialDate")
            season = game.get("season")
            status = game.get("status", {}).get("detailedState", "")
            venue_name = game.get("venue", {}).get("name", "")

            home_pitcher_id = (
                home.get("probablePitcher", {}).get("id")
            )
            away_pitcher_id = (
                away.get("probablePitcher", {}).get("id")
            )

            cursor.execute(
                """
                INSERT INTO games (
                    game_id,
                    game_date,
                    season,
                    status,
                    home_team_id,
                    away_team_id,
                    home_score,
                    away_score,
                    venue_name,
                    home_starting_pitcher_id,
                    away_starting_pitcher_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(game_id) DO UPDATE SET
                    game_date = excluded.game_date,
                    season = excluded.season,
                    status = excluded.status,
                    home_team_id = excluded.home_team_id,
                    away_team_id = excluded.away_team_id,
                    home_score = excluded.home_score,
                    away_score = excluded.away_score,
                    venue_name = excluded.venue_name,
                    home_starting_pitcher_id =
                        excluded.home_starting_pitcher_id,
                    away_starting_pitcher_id =
                        excluded.away_starting_pitcher_id
                """,
                (
                    game["gamePk"],
                    game_date,
                    int(season),
                    status,
                    int(home_team_id),
                    int(away_team_id),
                    safe_score(home),
                    safe_score(away),
                    venue_name,
                    home_pitcher_id,
                    away_pitcher_id,
                ),
            )

            inserted_or_updated += 1

        connection.commit()

    except sqlite3.Error:
        connection.rollback()
        raise

    finally:
        connection.close()

    return inserted_or_updated, skipped


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download MLB regular-season games into The Bullpen."
    )

    parser.add_argument(
        "--start",
        required=True,
        type=validate_date,
        help="First date in YYYY-MM-DD format.",
    )

    parser.add_argument(
        "--end",
        required=True,
        type=validate_date,
        help="Last date in YYYY-MM-DD format.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_arguments()

    if args.start > args.end:
        print("Error: the start date must be before the end date.")
        sys.exit(1)

    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        print("Run database/init_db.py first.")
        sys.exit(1)

    print(f"Downloading games from {args.start} through {args.end}...")

    session = create_session()

    try:
        games = download_schedule(
            session=session,
            start_date=args.start,
            end_date=args.end,
        )

        saved, skipped = save_games(games)

    except requests.RequestException as error:
        print(f"MLB API request failed: {error}")
        sys.exit(1)

    except (KeyError, TypeError, ValueError, sqlite3.Error) as error:
        print(f"Could not process the games: {error}")
        sys.exit(1)

    finally:
        session.close()

    print(f"Games received: {len(games)}")
    print(f"Games saved or updated: {saved}")
    print(f"Games skipped: {skipped}")
    print(f"Database: {DATABASE_PATH}")


if __name__ == "__main__":
    main()