from pathlib import Path
import sqlite3

import requests


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"

TEAMS_URL = "https://statsapi.mlb.com/api/v1/teams"


def download_mlb_teams() -> list[dict]:
    """Download active MLB teams from the MLB Stats API."""

    response = requests.get(
        TEAMS_URL,
        params={
            "sportId": 1,
            "hydrate": "division,league",
        },
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()
    return data.get("teams", [])


def save_teams(teams: list[dict]) -> None:
    """Save MLB teams into the local SQLite database."""

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        cursor = connection.cursor()

        for team in teams:
            cursor.execute(
                """
                INSERT INTO teams (
                    team_id,
                    abbreviation,
                    name,
                    league,
                    division
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(team_id) DO UPDATE SET
                    abbreviation = excluded.abbreviation,
                    name = excluded.name,
                    league = excluded.league,
                    division = excluded.division
                """,
                (
                    team["id"],
                    team.get("abbreviation", ""),
                    team.get("name", ""),
                    team.get("league", {}).get("name", ""),
                    team.get("division", {}).get("name", ""),
                ),
            )

        connection.commit()

    finally:
        connection.close()


def main() -> None:
    teams = download_mlb_teams()
    save_teams(teams)

    print(f"Saved {len(teams)} MLB teams to the database.")


if __name__ == "__main__":
    main()
    