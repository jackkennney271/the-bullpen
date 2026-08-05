from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATABASE_PATH = PROJECT_ROOT / "database" / "bullpen.db"
OUTPUT_PATH = PROJECT_ROOT / "data" / "processed" / "training_data.csv"


def load_feature_data(
    connection: sqlite3.Connection,
) -> pd.DataFrame:
    """Load and join all leakage-safe pregame feature tables."""

    query = """
        SELECT
            g.game_id,
            g.game_date,
            g.season,
            g.home_team_id,
            g.away_team_id,
            ht.abbreviation AS home_team,
            at.abbreviation AS away_team,
            g.home_score,
            g.away_score,

            e.home_elo_before,
            e.away_elo_before,
            e.home_win_probability AS elo_home_win_probability,

            r.home_games_played_before,
            r.away_games_played_before,

            r.home_win_pct_7,
            r.away_win_pct_7,
            r.home_runs_scored_avg_7,
            r.away_runs_scored_avg_7,
            r.home_runs_allowed_avg_7,
            r.away_runs_allowed_avg_7,
            r.home_run_diff_avg_7,
            r.away_run_diff_avg_7,

            r.home_win_pct_14,
            r.away_win_pct_14,
            r.home_runs_scored_avg_14,
            r.away_runs_scored_avg_14,
            r.home_runs_allowed_avg_14,
            r.away_runs_allowed_avg_14,
            r.home_run_diff_avg_14,
            r.away_run_diff_avg_14,

            r.home_win_pct_30,
            r.away_win_pct_30,
            r.home_runs_scored_avg_30,
            r.away_runs_scored_avg_30,
            r.home_runs_allowed_avg_30,
            r.away_runs_allowed_avg_30,
            r.home_run_diff_avg_30,
            r.away_run_diff_avg_30,

            r.home_home_win_pct,
            r.away_road_win_pct,
            r.home_current_streak,
            r.away_current_streak,

            s.home_starter_id,
            s.away_starter_id,
            s.home_prior_starts,
            s.away_prior_starts,
            s.home_starter_era_5,
            s.away_starter_era_5,
            s.home_starter_whip_5,
            s.away_starter_whip_5,
            s.home_starter_k_pct_5,
            s.away_starter_k_pct_5,
            s.home_starter_bb_pct_5,
            s.away_starter_bb_pct_5,
            s.home_starter_hr_per_9_5,
            s.away_starter_hr_per_9_5,
            s.home_starter_ip_per_start_5,
            s.away_starter_ip_per_start_5,
            s.home_starter_pitches_avg_5,
            s.away_starter_pitches_avg_5,
            s.home_starter_days_rest,
            s.away_starter_days_rest,
            s.home_starter_missing,
            s.away_starter_missing,

            b.home_bullpen_ip_1d,
            b.away_bullpen_ip_1d,
            b.home_bullpen_ip_3d,
            b.away_bullpen_ip_3d,
            b.home_bullpen_ip_7d,
            b.away_bullpen_ip_7d,

            b.home_bullpen_pitches_1d,
            b.away_bullpen_pitches_1d,
            b.home_bullpen_pitches_3d,
            b.away_bullpen_pitches_3d,
            b.home_bullpen_pitches_7d,
            b.away_bullpen_pitches_7d,

            b.home_relievers_used_1d,
            b.away_relievers_used_1d,
            b.home_relievers_used_3d,
            b.away_relievers_used_3d,

            b.home_bullpen_era_7d,
            b.away_bullpen_era_7d,
            b.home_bullpen_k_pct_7d,
            b.away_bullpen_k_pct_7d,
            b.home_bullpen_bb_pct_7d,
            b.away_bullpen_bb_pct_7d,

            b.home_bullpen_games_last_3d,
            b.away_bullpen_games_last_3d,
            b.home_played_yesterday,
            b.away_played_yesterday,
            b.home_bullpen_fatigue_score,
            b.away_bullpen_fatigue_score,

            CASE
                WHEN g.home_score > g.away_score THEN 1
                ELSE 0
            END AS home_won

        FROM games AS g

        JOIN teams AS ht
          ON ht.team_id = g.home_team_id

        JOIN teams AS at
          ON at.team_id = g.away_team_id

        JOIN game_elo AS e
          ON e.game_id = g.game_id

        JOIN game_rolling_team AS r
          ON r.game_id = g.game_id

        JOIN game_starter_features AS s
          ON s.game_id = g.game_id

        JOIN game_bullpen_features AS b
          ON b.game_id = g.game_id

        WHERE g.status = 'Final'
          AND g.home_score IS NOT NULL
          AND g.away_score IS NOT NULL
          AND g.home_score <> g.away_score

        ORDER BY
            g.game_date,
            g.game_id
    """

    return pd.read_sql_query(query, connection)


def add_difference_features(data: pd.DataFrame) -> pd.DataFrame:
    """
    Create home-minus-away matchup features.

    Positive values generally favor the home team.
    """

    data = data.copy()

    difference_pairs = {
        "elo_difference": (
            "home_elo_before",
            "away_elo_before",
        ),
        "win_pct_7_difference": (
            "home_win_pct_7",
            "away_win_pct_7",
        ),
        "runs_scored_7_difference": (
            "home_runs_scored_avg_7",
            "away_runs_scored_avg_7",
        ),
        "runs_allowed_7_difference": (
            "away_runs_allowed_avg_7",
            "home_runs_allowed_avg_7",
        ),
        "run_diff_7_difference": (
            "home_run_diff_avg_7",
            "away_run_diff_avg_7",
        ),
        "win_pct_14_difference": (
            "home_win_pct_14",
            "away_win_pct_14",
        ),
        "runs_scored_14_difference": (
            "home_runs_scored_avg_14",
            "away_runs_scored_avg_14",
        ),
        "runs_allowed_14_difference": (
            "away_runs_allowed_avg_14",
            "home_runs_allowed_avg_14",
        ),
        "run_diff_14_difference": (
            "home_run_diff_avg_14",
            "away_run_diff_avg_14",
        ),
        "win_pct_30_difference": (
            "home_win_pct_30",
            "away_win_pct_30",
        ),
        "runs_scored_30_difference": (
            "home_runs_scored_avg_30",
            "away_runs_scored_avg_30",
        ),
        "runs_allowed_30_difference": (
            "away_runs_allowed_avg_30",
            "home_runs_allowed_avg_30",
        ),
        "run_diff_30_difference": (
            "home_run_diff_avg_30",
            "away_run_diff_avg_30",
        ),
        "split_win_pct_difference": (
            "home_home_win_pct",
            "away_road_win_pct",
        ),
        "streak_difference": (
            "home_current_streak",
            "away_current_streak",
        ),
        "starter_era_5_difference": (
            "away_starter_era_5",
            "home_starter_era_5",
        ),
        "starter_whip_5_difference": (
            "away_starter_whip_5",
            "home_starter_whip_5",
        ),
        "starter_k_pct_5_difference": (
            "home_starter_k_pct_5",
            "away_starter_k_pct_5",
        ),
        "starter_bb_pct_5_difference": (
            "away_starter_bb_pct_5",
            "home_starter_bb_pct_5",
        ),
        "starter_hr_per_9_5_difference": (
            "away_starter_hr_per_9_5",
            "home_starter_hr_per_9_5",
        ),
        "starter_ip_per_start_5_difference": (
            "home_starter_ip_per_start_5",
            "away_starter_ip_per_start_5",
        ),
        "starter_days_rest_difference": (
            "home_starter_days_rest",
            "away_starter_days_rest",
        ),
        "bullpen_ip_1d_difference": (
            "away_bullpen_ip_1d",
            "home_bullpen_ip_1d",
        ),
        "bullpen_ip_3d_difference": (
            "away_bullpen_ip_3d",
            "home_bullpen_ip_3d",
        ),
        "bullpen_pitches_3d_difference": (
            "away_bullpen_pitches_3d",
            "home_bullpen_pitches_3d",
        ),
        "bullpen_era_7d_difference": (
            "away_bullpen_era_7d",
            "home_bullpen_era_7d",
        ),
        "bullpen_k_pct_7d_difference": (
            "home_bullpen_k_pct_7d",
            "away_bullpen_k_pct_7d",
        ),
        "bullpen_bb_pct_7d_difference": (
            "away_bullpen_bb_pct_7d",
            "home_bullpen_bb_pct_7d",
        ),
        "bullpen_fatigue_difference": (
            "away_bullpen_fatigue_score",
            "home_bullpen_fatigue_score",
        ),
    }

    for feature_name, (first_column, second_column) in difference_pairs.items():
        data[feature_name] = data[first_column] - data[second_column]

    return data


def add_data_quality_flags(data: pd.DataFrame) -> pd.DataFrame:
    """Add flags identifying early-season or limited-history games."""

    data = data.copy()

    data["home_has_7_team_games"] = (
        data["home_games_played_before"] >= 7
    ).astype(int)

    data["away_has_7_team_games"] = (
        data["away_games_played_before"] >= 7
    ).astype(int)

    data["home_has_14_team_games"] = (
        data["home_games_played_before"] >= 14
    ).astype(int)

    data["away_has_14_team_games"] = (
        data["away_games_played_before"] >= 14
    ).astype(int)

    data["home_starter_has_3_starts"] = (
        data["home_prior_starts"] >= 3
    ).astype(int)

    data["away_starter_has_3_starts"] = (
        data["away_prior_starts"] >= 3
    ).astype(int)

    data["both_starters_available"] = (
        (data["home_starter_missing"] == 0)
        & (data["away_starter_missing"] == 0)
    ).astype(int)

    return data


def save_training_data(
    connection: sqlite3.Connection,
    data: pd.DataFrame,
) -> None:
    """Save the master feature set to SQLite and CSV."""

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    data.to_sql(
        "game_model_features",
        connection,
        if_exists="replace",
        index=False,
    )

    data.to_csv(
        OUTPUT_PATH,
        index=False,
    )


def print_summary(data: pd.DataFrame) -> None:
    """Print useful validation information."""

    print()
    print("Master training dataset created successfully.")
    print(f"Rows: {len(data):,}")
    print(f"Columns: {len(data.columns):,}")
    print(
        "Date range: "
        f"{data['game_date'].min()} through "
        f"{data['game_date'].max()}"
    )

    print()
    print("Games by season:")

    season_counts = (
        data.groupby("season")
        .size()
        .sort_index()
    )

    for season, count in season_counts.items():
        print(f"  {season}: {count:,}")

    print()
    print("Home-team win rate:")

    home_win_rate = data["home_won"].mean()
    print(f"  {home_win_rate:.1%}")

    print()
    print("Missing-value percentages:")

    missing_percentages = (
        data.isna()
        .mean()
        .sort_values(ascending=False)
    )

    for column, percentage in missing_percentages.head(15).items():
        if percentage > 0:
            print(f"  {column}: {percentage:.1%}")

    print()
    print(f"SQLite table: game_model_features")
    print(f"CSV file: {OUTPUT_PATH}")


def build_training_data() -> None:
    """Build the complete modeling dataset."""

    if not DATABASE_PATH.exists():
        raise FileNotFoundError(
            f"Database not found: {DATABASE_PATH}"
        )

    connection = sqlite3.connect(DATABASE_PATH)

    try:
        print("Joining feature tables...")

        data = load_feature_data(connection)

        if data.empty:
            print("No matching games were found.")
            print(
                "Make sure Elo, rolling team, starter, "
                "and bullpen scripts have all been run."
            )
            return

        print("Creating matchup differences...")
        data = add_difference_features(data)

        print("Creating data-quality flags...")
        data = add_data_quality_flags(data)

        print("Saving training dataset...")
        save_training_data(connection, data)

        print_summary(data)

    finally:
        connection.close()


if __name__ == "__main__":
    build_training_data()