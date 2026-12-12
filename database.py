"""Database layer for the Fantasy Cricket desktop application.

Manages SQLite connectivity, schema initialization for the three required
tables (match, stats, teams), seeding of the official Internshala PDF
sample dataset, and CRUD operations isolated from GUI logic.
"""

from __future__ import annotations

from contextlib import contextmanager
import os
import sqlite3
from typing import Any, Dict, Iterator, List, Optional


DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cricket.db")

# Exact sample player career statistics from the project specification PDF (Page 6).
# Columns: (player, matches, runs, 100s, 50s, value, ctg)
SAMPLE_STATS_DATA = [
    ("Kohli", 189, 8257, 28, 43, 120, "BAT"),
    ("Yuvraj", 86, 3589, 10, 21, 100, "BAT"),
    ("Rahane", 158, 5435, 11, 31, 100, "BAT"),
    ("Dhawan", 25, 565, 2, 1, 85, "AR"),
    ("Dhoni", 78, 2573, 3, 19, 75, "BAT"),
    ("Axar", 67, 208, 0, 0, 100, "BWL"),
    ("Pandya", 70, 77, 0, 0, 75, "BWL"),
    ("Jadeja", 16, 1, 0, 0, 85, "BWL"),
    ("Kedar", 111, 675, 0, 1, 90, "BWL"),
    ("Ashwin", 136, 1914, 0, 10, 100, "AR"),
    ("Umesh", 296, 9496, 10, 64, 110, "WK"),
    ("Bumrah", 73, 1365, 0, 8, 60, "WK"),
    ("Bhuwaneshwar", 17, 289, 0, 2, 75, "AR"),
    ("Rohit", 304, 8701, 14, 52, 85, "BAT"),
    ("Kartick", 11, 111, 0, 0, 75, "AR"),
]

# Exact sample match performance statistics from the project specification PDF (Page 6).
# Columns: (Player, Scored, Faced, Fours, Sixes, Bowled, Maiden, Given, Wkts, Catches, Stumping, RO)
SAMPLE_MATCH_DATA = [
    ("Kohli", 102, 98, 8, 2, 0, 0, 0, 0, 0, 0, 1),
    ("Yuvraj", 12, 20, 1, 0, 48, 0, 36, 1, 0, 0, 0),
    ("Rahane", 49, 75, 3, 0, 0, 0, 0, 0, 1, 0, 0),
    ("Dhawan", 32, 35, 4, 0, 0, 0, 0, 0, 0, 0, 0),
    ("Dhoni", 56, 45, 3, 1, 0, 0, 0, 0, 3, 2, 0),
    ("Axar", 8, 4, 2, 0, 48, 2, 35, 1, 0, 0, 0),
    ("Pandya", 42, 36, 3, 3, 30, 0, 25, 0, 1, 0, 0),
    ("Jadeja", 18, 10, 1, 1, 60, 3, 50, 2, 1, 0, 1),
    ("Kedar", 65, 60, 7, 0, 24, 0, 24, 0, 0, 0, 0),
    ("Ashwin", 23, 42, 3, 0, 60, 2, 45, 6, 0, 0, 0),
    ("Umesh", 0, 0, 0, 0, 54, 0, 50, 4, 1, 0, 0),
    ("Bumrah", 0, 0, 0, 0, 60, 2, 49, 1, 0, 0, 0),
    ("Bhuwaneshwar", 15, 12, 2, 0, 60, 1, 46, 2, 0, 0, 0),
    ("Rohit", 46, 65, 5, 1, 0, 0, 0, 0, 1, 0, 0),
    ("Kartick", 29, 42, 3, 0, 0, 0, 0, 0, 2, 0, 1),
]

AVAILABLE_MATCHES = ["Match1"]


class DatabaseError(Exception):
    """Raised when a database operation fails."""


class DatabaseManager:
    """Encapsulates all SQLite database operations for Fantasy Cricket."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Create, yield, and cleanly close a configured SQLite connection."""
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON;")
        try:
            yield connection
        finally:
            connection.close()

    def initialize_database(self) -> None:
        """Create required tables and seed sample player data if tables are empty."""
        try:
            with self._connect() as conn:
                cursor = conn.cursor()

                # Table 2: stats (created first because match references stats.player)
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS stats (
                        player TEXT PRIMARY KEY,
                        matches INTEGER NOT NULL DEFAULT 0,
                        runs INTEGER NOT NULL DEFAULT 0,
                        "100s" INTEGER NOT NULL DEFAULT 0,
                        "50s" INTEGER NOT NULL DEFAULT 0,
                        value INTEGER NOT NULL DEFAULT 0,
                        ctg TEXT NOT NULL CHECK (ctg IN ('BAT', 'BWL', 'AR', 'WK'))
                    );
                    """
                )

                # Table 1: match (RO represents Run Out as specified in the PDF)
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS match (
                        Player TEXT PRIMARY KEY,
                        Scored INTEGER NOT NULL DEFAULT 0,
                        Faced INTEGER NOT NULL DEFAULT 0,
                        Fours INTEGER NOT NULL DEFAULT 0,
                        Sixes INTEGER NOT NULL DEFAULT 0,
                        Bowled INTEGER NOT NULL DEFAULT 0,
                        Maiden INTEGER NOT NULL DEFAULT 0,
                        Given INTEGER NOT NULL DEFAULT 0,
                        Wkts INTEGER NOT NULL DEFAULT 0,
                        Catches INTEGER NOT NULL DEFAULT 0,
                        Stumping INTEGER NOT NULL DEFAULT 0,
                        RO INTEGER NOT NULL DEFAULT 0,
                        FOREIGN KEY (Player) REFERENCES stats(player) ON DELETE CASCADE
                    );
                    """
                )

                # Table 3: teams
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS teams (
                        name TEXT PRIMARY KEY,
                        players TEXT NOT NULL,
                        value INTEGER NOT NULL DEFAULT 0
                    );
                    """
                )

                # Seed sample data only when tables are empty so existing data is preserved
                stats_count = cursor.execute("SELECT COUNT(*) FROM stats;").fetchone()[0]
                if stats_count == 0:
                    cursor.executemany(
                        """
                        INSERT INTO stats (player, matches, runs, "100s", "50s", value, ctg)
                        VALUES (?, ?, ?, ?, ?, ?, ?);
                        """,
                        SAMPLE_STATS_DATA,
                    )

                match_count = cursor.execute("SELECT COUNT(*) FROM match;").fetchone()[0]
                if match_count == 0:
                    cursor.executemany(
                        """
                        INSERT INTO match (
                            Player, Scored, Faced, Fours, Sixes,
                            Bowled, Maiden, Given, Wkts, Catches, Stumping, RO
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        SAMPLE_MATCH_DATA,
                    )

                conn.commit()
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to initialize database: {exc}") from exc

    def get_all_players(self) -> List[Dict[str, Any]]:
        """Return all players ordered by name."""
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    'SELECT player, matches, runs, "100s", "50s", value, ctg FROM stats ORDER BY player ASC;'
                ).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to fetch players: {exc}") from exc

    def get_players_by_category(self, category: str) -> List[Dict[str, Any]]:
        """Return all players belonging to a given category (BAT, BWL, AR, WK)."""
        try:
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT player, matches, runs, "100s", "50s", value, ctg
                    FROM stats
                    WHERE ctg = ?
                    ORDER BY player ASC;
                    """,
                    (category,),
                ).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to fetch players for category '{category}': {exc}") from exc

    def get_player_stats(self, player_name: str) -> Optional[Dict[str, Any]]:
        """Return career statistics for a single player, or None if not found."""
        try:
            with self._connect() as conn:
                row = conn.execute(
                    'SELECT player, matches, runs, "100s", "50s", value, ctg FROM stats WHERE player = ?;',
                    (player_name,),
                ).fetchone()
                return dict(row) if row else None
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to fetch stats for '{player_name}': {exc}") from exc

    def get_match_performances_for_players(
        self, player_names: List[str], match_name: str = "Match1"
    ) -> Dict[str, Dict[str, Any]]:
        """Return a mapping of player name -> match stats dictionary for the requested match."""
        if match_name not in AVAILABLE_MATCHES:
            raise DatabaseError(f"Unknown match '{match_name}'.")
        if not player_names:
            return {}

        placeholders = ", ".join("?" for _ in player_names)
        query = f"""
            SELECT Player, Scored, Faced, Fours, Sixes,
                   Bowled, Maiden, Given, Wkts, Catches, Stumping, RO
            FROM match
            WHERE Player IN ({placeholders});
        """
        try:
            with self._connect() as conn:
                rows = conn.execute(query, tuple(player_names)).fetchall()
                return {row["Player"]: dict(row) for row in rows}
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to fetch match data: {exc}") from exc

    def team_exists(self, team_name: str) -> bool:
        """Check whether a team with the given name already exists in the teams table."""
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT 1 FROM teams WHERE LOWER(name) = LOWER(?);",
                    (team_name.strip(),),
                ).fetchone()
                return row is not None
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to check team existence: {exc}") from exc

    def save_team(self, team_name: str, players: List[str], total_value: int) -> None:
        """Insert a new team or update an existing team in the teams table."""
        clean_name = team_name.strip()
        if not clean_name:
            raise ValueError("Team name cannot be empty.")

        players_csv = ",".join(players)
        try:
            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT name FROM teams WHERE LOWER(name) = LOWER(?);",
                    (clean_name,),
                ).fetchone()
                if existing:
                    conn.execute(
                        "UPDATE teams SET players = ?, value = ? WHERE name = ?;",
                        (players_csv, total_value, existing["name"]),
                    )
                else:
                    conn.execute(
                        "INSERT INTO teams (name, players, value) VALUES (?, ?, ?);",
                        (clean_name, players_csv, total_value),
                    )
                conn.commit()
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to save team '{clean_name}': {exc}") from exc

    def get_all_team_names(self) -> List[str]:
        """Return a sorted list of all saved team names."""
        try:
            with self._connect() as conn:
                rows = conn.execute("SELECT name FROM teams ORDER BY name ASC;").fetchall()
                return [row["name"] for row in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to list saved teams: {exc}") from exc

    def get_team(self, team_name: str) -> Optional[Dict[str, Any]]:
        """Load a saved team by name and parse its player list."""
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT name, players, value FROM teams WHERE name = ?;",
                    (team_name,),
                ).fetchone()
                if not row:
                    return None
                player_list = [p.strip() for p in row["players"].split(",") if p.strip()]
                return {
                    "name": row["name"],
                    "players": player_list,
                    "value": row["value"],
                }
        except sqlite3.Error as exc:
            raise DatabaseError(f"Failed to load team '{team_name}': {exc}") from exc
