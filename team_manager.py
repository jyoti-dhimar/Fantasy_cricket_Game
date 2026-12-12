"""Team composition, budget management, and persistence logic."""

from __future__ import annotations

from typing import Dict, List, Optional

from database import DatabaseManager
from players import Player, PlayerRepository


INITIAL_POINTS = 1000
MAX_TEAM_SIZE = 11

# Required composition from the PDF mockups and project specification
CATEGORY_LIMITS: Dict[str, int] = {
    "BAT": 4,
    "BWL": 3,
    "AR": 3,
    "WK": 1,
}

CATEGORY_LABELS: Dict[str, str] = {
    "BAT": "batsmen",
    "BWL": "bowlers",
    "AR": "all-rounders",
    "WK": "wicket-keeper",
}


class TeamValidationError(Exception):
    """Raised when a team selection or save rule is violated."""


class TeamManager:
    """Manages active fantasy team state, validation rules, and database saving/loading."""

    def __init__(
        self, db_manager: DatabaseManager, player_repo: PlayerRepository
    ) -> None:
        self._db = db_manager
        self._repo = player_repo

        self.team_name: str = ""
        self.points_available: int = INITIAL_POINTS
        self.points_used: int = 0
        self.selected_players: List[Player] = []

    @property
    def is_active(self) -> bool:
        """Return True if a team is currently created or opened."""
        return bool(self.team_name)

    def start_new_team(self, team_name: str) -> None:
        """Validate team name and initialize a blank team with 1000 points."""
        cleaned = team_name.strip()
        if not cleaned:
            raise TeamValidationError("Team name cannot be empty.")

        self.team_name = cleaned
        self.points_available = INITIAL_POINTS
        self.points_used = 0
        self.selected_players = []

    def get_category_counts(self) -> Dict[str, int]:
        """Return current player count for each category."""
        counts = {category: 0 for category in CATEGORY_LIMITS}
        for player in self.selected_players:
            counts[player.category] += 1
        return counts

    def get_selected_player_names(self) -> List[str]:
        """Return names of currently selected players in selection order."""
        return [player.name for player in self.selected_players]

    def add_player(self, player_name: str) -> Player:
        """Validate selection rules and add a player to the current team."""
        if not self.is_active:
            raise TeamValidationError("Create a new team or open an existing team first.")

        if any(player.name == player_name for player in self.selected_players):
            raise TeamValidationError(f"{player_name} is already in your team.")

        player = self._repo.get_player(player_name)
        if player is None:
            raise TeamValidationError(f"Player '{player_name}' was not found in the database.")

        if len(self.selected_players) >= MAX_TEAM_SIZE:
            raise TeamValidationError(
                f"You can't select more than {MAX_TEAM_SIZE} players in a team."
            )

        counts = self.get_category_counts()
        limit = CATEGORY_LIMITS[player.category]
        if counts[player.category] >= limit:
            label = CATEGORY_LABELS[player.category]
            unit = label if limit > 1 else label
            raise TeamValidationError(
                f"You can't select more than {limit} {unit}."
            )

        if player.value > self.points_available:
            raise TeamValidationError(
                f"Insufficient points! {player.name} costs {player.value} points, "
                f"but only {self.points_available} points are available."
            )

        self.selected_players.append(player)
        self.points_used += player.value
        self.points_available -= player.value
        return player

    def remove_player(self, player_name: str) -> Player:
        """Remove a selected player from the team and refund their point value."""
        if not self.is_active:
            raise TeamValidationError("No active team.")

        for index, player in enumerate(self.selected_players):
            if player.name == player_name:
                removed = self.selected_players.pop(index)
                self.points_used -= removed.value
                self.points_available += removed.value
                return removed

        raise TeamValidationError(f"Player '{player_name}' is not in the current team.")

    def validate_for_save(self) -> None:
        """Verify that the team has an active name and exact required composition."""
        if not self.is_active:
            raise TeamValidationError("Please create or open a team before saving.")

        if len(self.selected_players) != MAX_TEAM_SIZE:
            counts = self.get_category_counts()
            raise TeamValidationError(
                f"A complete team must have exactly {MAX_TEAM_SIZE} players "
                f"(currently {len(self.selected_players)}).\n\n"
                f"Required: 4 BAT, 3 BWL, 3 AR, 1 WK\n"
                f"Current: {counts['BAT']} BAT, {counts['BWL']} BWL, "
                f"{counts['AR']} AR, {counts['WK']} WK"
            )

        counts = self.get_category_counts()
        for category, required_count in CATEGORY_LIMITS.items():
            if counts[category] != required_count:
                raise TeamValidationError(
                    f"Invalid team composition for {category}: "
                    f"expected {required_count}, got {counts[category]}."
                )

        if self.points_used > INITIAL_POINTS or self.points_available < 0:
            raise TeamValidationError("Points used cannot exceed 1000.")

    def save_current_team(self) -> None:
        """Validate and persist the active team to the SQLite database."""
        self.validate_for_save()
        self._db.save_team(
            team_name=self.team_name,
            players=self.get_selected_player_names(),
            total_value=self.points_used,
        )

    def open_team(self, team_name: str) -> None:
        """Load an existing saved team from the database into active state."""
        team_data = self._db.get_team(team_name)
        if team_data is None:
            raise TeamValidationError(f"Saved team '{team_name}' was not found.")

        loaded_players: List[Player] = []
        total_value = 0
        for name in team_data["players"]:
            player = self._repo.get_player(name)
            if player is None:
                raise TeamValidationError(
                    f"Saved player '{name}' no longer exists in the stats table."
                )
            loaded_players.append(player)
            total_value += player.value

        if total_value > INITIAL_POINTS:
            raise TeamValidationError(
                f"Saved team '{team_name}' exceeds maximum {INITIAL_POINTS} points."
            )

        self.team_name = str(team_data["name"])
        self.selected_players = loaded_players
        self.points_used = total_value
        self.points_available = INITIAL_POINTS - total_value

    def get_saved_team_names(self) -> List[str]:
        """Return all saved team names from the database."""
        return self._db.get_all_team_names()

    def team_exists(self, team_name: str) -> bool:
        """Return True if a team with this name already exists in the database."""
        return self._db.team_exists(team_name)
