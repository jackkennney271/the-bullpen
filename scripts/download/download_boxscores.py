from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"

BOXSCORE_URL = "https://statsapi.mlb.com/api/v1/game/{game_id}/boxscore"


def create_session() -> requests.Session:
    """Create a requests session with retry handling."""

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
            "User-Agent": "The-Bullpen/0.4",
            "Accept": "application/json",
        }
    )

    return session


def innings_to_outs(innings_pitched: str | None) -> int | None:
    """Convert MLB innings notation such as 5.2 into total outs."""

    if not innings_pitched:
        return None

    whole, _, partial = innings_pitched.partition(".")

    outs = int(whole) * 3

    if partial == "1":
        outs += 1
    elif partial == "2":
        outs += 2

    return outs


def outs_to_innings(outs: int | None) -> float | None:
    """Convert total outs back into MLB innings notation."""

    if outs is None:
        return None

    whole = outs // 3
    remainder = outs % 3

    return float(f"{whole}.{remainder}")


def get_pending_game_ids() -> list[int]:
    """
    Return every final game that does not yet have pitcher appearances.

    This allows the script to resume automatically and skip games that
    were already processed successfully.
    """

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT g.game_id
            FROM games AS g
            WHERE g.status = 'Final'
              AND NOT EXISTS (
                  SELECT 1
                  FROM pitcher_appearances AS p
                  WHERE p.game_id = g.game_id
              )
            ORDER BY g.game_date, g.game_id
            """
        )

        return [row[0] for row in cursor.fetchall()]

    finally:
        connection.close()


def save_player(
    cursor: sqlite3.Cursor,
    player_id: int,
    player_data: dict[str, Any],
) -> None:
    """Insert or update a pitcher in the players table."""

    person = player_data.get("person", {})
    position = player_data.get("position", {})

    cursor.execute(
        """
        INSERT INTO players (
            player_id,
            full_name,
            primary_position,
            bats,
            throws
        )
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(player_id) DO UPDATE SET
            full_name = excluded.full_name,
            primary_position = excluded.primary_position
        """,
        (
            player_id,
            person.get("fullName", f"Player {player_id}"),
            position.get("abbreviation", ""),
            "",
            "",
        ),
    )


def save_pitcher_appearance(
    cursor: sqlite3.Cursor,
    game_id: int,
    team_id: int,
    player_id: int,
    player_data: dict[str, Any],
    starter_id: int | None,
) -> None:
    """Insert or update one pitcher's appearance for a game."""

    pitching = player_data.get("stats", {}).get("pitching", {})

    innings = outs_to_innings(
        innings_to_outs(pitching.get("inningsPitched"))
    )

    cursor.execute(
        """
        INSERT INTO pitcher_appearances (
            game_id,
            player_id,
            team_id,
            is_starting_pitcher,
            innings_pitched,
            hits_allowed,
            runs_allowed,
            earned_runs,
            walks,
            strikeouts,
            home_runs_allowed,
            pitches_thrown,
            batters_faced
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(game_id, player_id) DO UPDATE SET
            team_id = excluded.team_id,
            is_starting_pitcher = excluded.is_starting_pitcher,
            innings_pitched = excluded.innings_pitched,
            hits_allowed = excluded.hits_allowed,
            runs_allowed = excluded.runs_allowed,
            earned_runs = excluded.earned_runs,
            walks = excluded.walks,
            strikeouts = excluded.strikeouts,
            home_runs_allowed = excluded.home_runs_allowed,
            pitches_thrown = excluded.pitches_thrown,
            batters_faced = excluded.batters_faced
        """,
        (
            game_id,
            player_id,
            team_id,
            int(player_id == starter_id),
            innings,
            pitching.get("hits"),
            pitching.get("runs"),
            pitching.get("earnedRuns"),
            pitching.get("baseOnBalls"),
            pitching.get("strikeOuts"),
            pitching.get("homeRuns"),
            pitching.get("numberOfPitches"),
            pitching.get("battersFaced"),
        ),
    )


def process_team(
    cursor: sqlite3.Cursor,
    game_id: int,
    team_data: dict[str, Any],
) -> int | None:
    """Save all pitchers for one team and return the starter ID."""

    team_id = team_data.get("team", {}).get("id")
    pitcher_ids = team_data.get("pitchers", [])
    players = team_data.get("players", {})

    if team_id is None or not pitcher_ids:
        return None

    starter_id = pitcher_ids[0]

    for player_id in pitcher_ids:
        player_data = players.get(f"ID{player_id}", {})

        save_player(
            cursor=cursor,
            player_id=player_id,
            player_data=player_data,
        )

        save_pitcher_appearance(
            cursor=cursor,
            game_id=game_id,
            team_id=team_id,
            player_id=player_id,
            player_data=player_data,
            starter_id=starter_id,
        )

    return starter_id


def process_game(
    session: requests.Session,
    game_id: int,
) -> None:
    """Download and save one game's pitcher boxscore data."""

    response = session.get(
        BOXSCORE_URL.format(game_id=game_id),
        timeout=60,
    )
    response.raise_for_status()

    payload = response.json()
    teams = payload.get("teams", {})

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        cursor = connection.cursor()

        away_starter_id = process_team(
            cursor,
            game_id,
            teams.get("away", {}),
        )

        home_starter_id = process_team(
            cursor,
            game_id,
            teams.get("home", {}),
        )

        cursor.execute(
            """
            UPDATE games
            SET home_starting_pitcher_id = ?,
                away_starting_pitcher_id = ?
            WHERE game_id = ?
            """,
            (
                home_starter_id,
                away_starter_id,
                game_id,
            ),
        )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


def main() -> None:
    """Process every remaining final game in the database."""

    if not DATABASE_PATH.exists():
        print(f"Database not found: {DATABASE_PATH}")
        return

    game_ids = get_pending_game_ids()

    if not game_ids:
        print("No pending games found.")
        return

    print(f"Processing {len(game_ids)} remaining games...")

    session = create_session()

    completed = 0
    failed = 0

    try:
        for index, game_id in enumerate(game_ids, start=1):
            try:
                process_game(session, game_id)
                completed += 1

                print(
                    f"[{index}/{len(game_ids)}] "
                    f"Saved game {game_id}"
                )

            except requests.RequestException as error:
                failed += 1

                print(
                    f"[{index}/{len(game_ids)}] "
                    f"Failed game {game_id}: {error}"
                )

            except (sqlite3.Error, KeyError, TypeError, ValueError) as error:
                failed += 1

                print(
                    f"[{index}/{len(game_ids)}] "
                    f"Could not process game {game_id}: {error}"
                )

            time.sleep(0.15)

    finally:
        session.close()

    print()
    print("Boxscore download finished.")
    print(f"Completed: {completed}")
    print(f"Failed: {failed}")

    remaining = get_pending_game_ids()
    print(f"Remaining games: {len(remaining)}")


if __name__ == "__main__":
    main()