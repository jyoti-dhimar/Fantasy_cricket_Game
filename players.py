"""Player data model and repository helpers for Fantasy Cricket."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from database import DatabaseManager


VALID_CATEGORIES = ("BAT", "BWL", "AR", "WK")


@dataclass(frozen=True)
class Player:
    """Represents a cricket player and their career attributes."""

    name: str
    matches: int
    runs: int
    hundreds: int
    fifties: int
    value: int
    category: str

    @classmethod
    def from_row(cls, row: Dict[str, object]) -> "Player":
        """Build a Player instance from a database row dictionary."""
        return cls(
            name=str(row["player"]),
            matches=int(row["matches"]),
            runs=int(row["runs"]),
            hundreds=int(row["100s"]),
            fifties=int(row["50s"]),
            value=int(row["value"]),
            category=str(row["ctg"]),
        )


class PlayerRepository:
    """Provides category filtering and lookup over stored cricket players."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db = db_manager

    def get_all_players(self) -> List[Player]:
        """Fetch all players from the database."""
        return [Player.from_row(row) for row in self._db.get_all_players()]

    def get_players_by_category(self, category: str) -> List[Player]:
        """Fetch all players in the given category (BAT, BWL, AR, or WK)."""
        normalized = category.strip().upper()
        if normalized not in VALID_CATEGORIES:
            raise ValueError(f"Invalid player category: {category}")
        return [Player.from_row(row) for row in self._db.get_players_by_category(normalized)]

    def get_available_players_for_category(
        self, category: str, selected_names: List[str]
    ) -> List[Player]:
        """Return players in a category excluding those already selected in the team."""
        selected_set = set(selected_names)
        return [
            player
            for player in self.get_players_by_category(category)
            if player.name not in selected_set
        ]

    def get_player(self, name: str) -> Optional[Player]:
        """Return a single Player by exact name, or None if missing."""
        row = self._db.get_player_stats(name)
        return Player.from_row(row) if row else None
