"""Main PyQt5 GUI entry point for the Fantasy Cricket desktop application."""

from __future__ import annotations

import os
import sys
from typing import Dict, Optional

from PyQt5 import uic
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QInputDialog,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
)

from database import AVAILABLE_MATCHES, DatabaseError, DatabaseManager
from players import Player, PlayerRepository
from scoring import TeamScorer
from team_manager import TeamManager, TeamValidationError


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAIN_UI_PATH = os.path.join(BASE_DIR, "fantasy_cricket.ui")
EVALUATE_UI_PATH = os.path.join(BASE_DIR, "evaluate_team.ui")


class EvaluateTeamDialog(QDialog):
    """Dialog window for evaluating a saved fantasy team against match data."""

    def __init__(
        self,
        db_manager: DatabaseManager,
        scorer: TeamScorer,
        parent: Optional[QMainWindow] = None,
    ) -> None:
        super().__init__(parent)
        uic.loadUi(EVALUATE_UI_PATH, self)

        self._db = db_manager
        self._scorer = scorer

        self._populate_dropdowns()
        self._connect_signals()

    def _populate_dropdowns(self) -> None:
        """Load saved teams and available matches into the combo boxes."""
        self.comboTeam.clear()
        self.comboTeam.addItem("Select Team")
        for team_name in self._db.get_all_team_names():
            self.comboTeam.addItem(team_name)

        self.comboMatch.clear()
        self.comboMatch.addItem("Select Match")
        for match_name in AVAILABLE_MATCHES:
            self.comboMatch.addItem(match_name)

    def _connect_signals(self) -> None:
        """Wire dialog actions and synchronize the player/score list scrollbars."""
        self.comboTeam.currentIndexChanged.connect(self._on_team_selection_changed)
        self.btnCalculateScore.clicked.connect(self._on_calculate_score)

        self.listPlayers.verticalScrollBar().valueChanged.connect(
            self.listPoints.verticalScrollBar().setValue
        )
        self.listPoints.verticalScrollBar().valueChanged.connect(
            self.listPlayers.verticalScrollBar().setValue
        )

    def _on_team_selection_changed(self) -> None:
        """Preview players of the chosen team and reset calculated scores."""
        self.listPlayers.clear()
        self.listPoints.clear()
        self.lblTotalScore.setText("0")

        team_name = self.comboTeam.currentText()
        if team_name == "Select Team":
            return

        try:
            team = self._db.get_team(team_name)
        except DatabaseError as exc:
            QMessageBox.critical(self, "Database Error", str(exc))
            return

        if team:
            for player_name in team["players"]:
                self.listPlayers.addItem(player_name)

    def _on_calculate_score(self) -> None:
        """Evaluate the selected team against the selected match and show scores."""
        team_name = self.comboTeam.currentText()
        match_name = self.comboMatch.currentText()

        if team_name == "Select Team":
            QMessageBox.warning(
                self, "Selection Required", "Please select a saved team first."
            )
            return

        if match_name == "Select Match":
            QMessageBox.warning(
                self, "Selection Required", "Please select a match to evaluate."
            )
            return

        try:
            player_scores, total_score = self._scorer.evaluate_team(
                team_name=team_name, match_name=match_name
            )
        except (DatabaseError, ValueError) as exc:
            QMessageBox.critical(self, "Evaluation Error", str(exc))
            return

        self.listPlayers.clear()
        self.listPoints.clear()

        for result in player_scores:
            player_item = QListWidgetItem(result.player_name)
            player_item.setToolTip(
                f"Batting: {result.batting_points} | "
                f"Bowling: {result.bowling_points} | "
                f"Fielding: {result.fielding_points}"
            )
            self.listPlayers.addItem(player_item)

            score_item = QListWidgetItem(str(result.total_points))
            score_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.listPoints.addItem(score_item)

        self.lblTotalScore.setText(str(total_score))


class FantasyCricketWindow(QMainWindow):
    """Main application window for creating, managing, and saving fantasy teams."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        super().__init__()
        uic.loadUi(MAIN_UI_PATH, self)

        self._db = DatabaseManager(db_path) if db_path else DatabaseManager()
        self._db.initialize_database()

        self._repo = PlayerRepository(self._db)
        self._team_manager = TeamManager(self._db, self._repo)
        self._scorer = TeamScorer(self._db)

        self._category_buttons: Dict[object, str] = {
            self.rbBat: "BAT",
            self.rbBwl: "BWL",
            self.rbAr: "AR",
            self.rbWk: "WK",
        }
        self._button_group = QButtonGroup(self)
        for button in self._category_buttons:
            self._button_group.addButton(button)

        self._connect_signals()
        self._set_selection_enabled(False)
        self.statusBar().showMessage(
            "Select 'Manage Teams -> NEW Team' or 'OPEN Team' to begin."
        )

    def _connect_signals(self) -> None:
        """Connect menu actions, category radio buttons, and player list interactions."""
        self.actionNew_Team.triggered.connect(self.on_new_team)
        self.actionOpen_Team.triggered.connect(self.on_open_team)
        self.actionSave_Team.triggered.connect(self.on_save_team)
        self.actionEvaluate_Team.triggered.connect(self.on_evaluate_team)

        self._button_group.buttonClicked.connect(self._on_category_button_clicked)

        self.listAvailable.itemDoubleClicked.connect(self._on_add_player_item)
        self.listSelected.itemDoubleClicked.connect(self._on_remove_player_item)
        self.btnAddPlayer.clicked.connect(self._on_add_selected_button)
        self.btnRemovePlayer.clicked.connect(self._on_remove_selected_button)

    def _set_selection_enabled(self, enabled: bool) -> None:
        """Enable or disable player selection controls."""
        for button in self._category_buttons:
            button.setEnabled(enabled)
        self.listAvailable.setEnabled(enabled)
        self.listSelected.setEnabled(enabled)
        self.btnAddPlayer.setEnabled(enabled)
        self.btnRemovePlayer.setEnabled(enabled)

    def _current_category(self) -> str:
        """Return the currently checked category code (defaults to 'BAT')."""
        checked = self._button_group.checkedButton()
        return self._category_buttons.get(checked, "BAT")

    def _refresh_ui(self) -> None:
        """Synchronize all counters, points labels, team name, and player lists."""
        if not self._team_manager.is_active:
            self.lblBatCount.setText("##")
            self.lblBwlCount.setText("##")
            self.lblArCount.setText("##")
            self.lblWkCount.setText("##")
            self.lblPointsAvailable.setText("####")
            self.lblPointsUsed.setText("####")
            self.lblTeamName.setText("Displayed Here")
            self.listAvailable.clear()
            self.listSelected.clear()
            return

        counts = self._team_manager.get_category_counts()
        self.lblBatCount.setText(str(counts["BAT"]))
        self.lblBwlCount.setText(str(counts["BWL"]))
        self.lblArCount.setText(str(counts["AR"]))
        self.lblWkCount.setText(str(counts["WK"]))

        self.lblPointsAvailable.setText(str(self._team_manager.points_available))
        self.lblPointsUsed.setText(str(self._team_manager.points_used))
        self.lblTeamName.setText(self._team_manager.team_name)

        self._populate_available_list(self._current_category())
        self._populate_selected_list()

    def _create_player_item(self, player: Player, show_category: bool = False) -> QListWidgetItem:
        """Create a list item storing the player's exact name in Qt.UserRole."""
        label = (
            f"{player.name}  ({player.category} - {player.value} pts)"
            if show_category
            else f"{player.name}  ({player.value} pts)"
        )
        item = QListWidgetItem(label)
        item.setData(Qt.UserRole, player.name)
        item.setToolTip(
            f"Player: {player.name}\n"
            f"Category: {player.category}\n"
            f"Value: {player.value} pts\n"
            f"Matches: {player.matches} | Runs: {player.runs} | "
            f"100s: {player.hundreds} | 50s: {player.fifties}"
        )
        return item

    def _populate_available_list(self, category: str) -> None:
        """Populate the left list widget with unselected players from the chosen category."""
        self.listAvailable.clear()
        try:
            players = self._repo.get_available_players_for_category(
                category, self._team_manager.get_selected_player_names()
            )
        except (DatabaseError, ValueError) as exc:
            QMessageBox.critical(self, "Error Loading Players", str(exc))
            return

        for player in players:
            self.listAvailable.addItem(self._create_player_item(player))

    def _populate_selected_list(self) -> None:
        """Populate the right list widget with currently selected team players."""
        self.listSelected.clear()
        for player in self._team_manager.selected_players:
            self.listSelected.addItem(
                self._create_player_item(player, show_category=True)
            )

    def _on_category_button_clicked(self, button: object) -> None:
        """Refresh the available players list when a category radio button is clicked."""
        if not self._team_manager.is_active:
            return
        category = self._category_buttons.get(button, "BAT")
        self._populate_available_list(category)
        self.statusBar().showMessage(f"Showing available {category} players.")

    def _on_add_player_item(self, item: Optional[QListWidgetItem]) -> None:
        """Add the clicked/selected available player to the active team."""
        if item is None:
            return
        player_name = str(item.data(Qt.UserRole))
        try:
            added = self._team_manager.add_player(player_name)
        except (TeamValidationError, DatabaseError) as exc:
            QMessageBox.critical(self, "Selection Error", str(exc))
            return

        self._refresh_ui()
        self.statusBar().showMessage(
            f"Added {added.name} ({added.value} pts). "
            f"{len(self._team_manager.selected_players)}/11 players selected."
        )

    def _on_remove_player_item(self, item: Optional[QListWidgetItem]) -> None:
        """Remove the clicked/selected player from the active team."""
        if item is None:
            return
        player_name = str(item.data(Qt.UserRole))
        try:
            removed = self._team_manager.remove_player(player_name)
        except TeamValidationError as exc:
            QMessageBox.warning(self, "Removal Error", str(exc))
            return

        self._refresh_ui()
        self.statusBar().showMessage(
            f"Removed {removed.name}. Refunded {removed.value} pts."
        )

    def _on_add_selected_button(self) -> None:
        """Handle clicking the '>' button to add the highlighted player."""
        current_item = self.listAvailable.currentItem()
        if current_item is None:
            QMessageBox.information(
                self, "Add Player", "Please highlight a player in the left list first."
            )
            return
        self._on_add_player_item(current_item)

    def _on_remove_selected_button(self) -> None:
        """Handle clicking the '<' button to remove the highlighted player."""
        current_item = self.listSelected.currentItem()
        if current_item is None:
            QMessageBox.information(
                self, "Remove Player", "Please highlight a player in the right list first."
            )
            return
        self._on_remove_player_item(current_item)

    def on_new_team(self) -> None:
        """Prompt for a team name and start a fresh 1000-point fantasy team."""
        team_name, ok = QInputDialog.getText(
            self, "New Team", "Enter your fantasy team name:"
        )
        if not ok:
            return

        cleaned = team_name.strip()
        if not cleaned:
            QMessageBox.warning(self, "Invalid Name", "Team name cannot be empty.")
            return

        try:
            if self._team_manager.team_exists(cleaned):
                reply = QMessageBox.question(
                    self,
                    "Team Already Exists",
                    f"A saved team named '{cleaned}' already exists.\n"
                    "Start a new team with this name (saving will update it)?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if reply != QMessageBox.Yes:
                    return

            self._team_manager.start_new_team(cleaned)
        except (TeamValidationError, DatabaseError) as exc:
            QMessageBox.critical(self, "Error Creating Team", str(exc))
            return

        self._set_selection_enabled(True)
        self.rbBat.setChecked(True)
        self._refresh_ui()
        self.statusBar().showMessage(
            f"Created team '{cleaned}' with 1000 points. Double-click players to add."
        )

    def on_open_team(self) -> None:
        """Display saved teams and load the chosen team into the editor."""
        try:
            team_names = self._team_manager.get_saved_team_names()
        except DatabaseError as exc:
            QMessageBox.critical(self, "Database Error", str(exc))
            return

        if not team_names:
            QMessageBox.information(
                self,
                "Open Team",
                "No saved teams found in the database. Create and save a team first.",
            )
            return

        selected_name, ok = QInputDialog.getItem(
            self, "Open Team", "Choose a saved team:", team_names, 0, False
        )
        if not ok or not selected_name:
            return

        try:
            self._team_manager.open_team(selected_name)
        except (TeamValidationError, DatabaseError) as exc:
            QMessageBox.critical(self, "Error Opening Team", str(exc))
            return

        self._set_selection_enabled(True)
        self.rbBat.setChecked(True)
        self._refresh_ui()
        self.statusBar().showMessage(f"Opened saved team '{selected_name}'.")

    def on_save_team(self) -> None:
        """Validate team composition and save or update the team in SQLite."""
        try:
            self._team_manager.save_current_team()
        except TeamValidationError as exc:
            QMessageBox.warning(self, "Cannot Save Team", str(exc))
            return
        except DatabaseError as exc:
            QMessageBox.critical(self, "Database Error", str(exc))
            return

        QMessageBox.information(
            self,
            "Team Saved",
            f"Team '{self._team_manager.team_name}' saved successfully!",
        )
        self.statusBar().showMessage(
            f"Saved team '{self._team_manager.team_name}' ({self._team_manager.points_used} pts used)."
        )

    def on_evaluate_team(self) -> None:
        """Open the Evaluate Team dialog to score any saved team against a match."""
        try:
            saved_teams = self._team_manager.get_saved_team_names()
        except DatabaseError as exc:
            QMessageBox.critical(self, "Database Error", str(exc))
            return

        if not saved_teams:
            QMessageBox.information(
                self,
                "Evaluate Team",
                "No saved teams available to evaluate. Please save a complete team first.",
            )
            return

        dialog = EvaluateTeamDialog(self._db, self._scorer, parent=self)
        dialog.exec_()


def main() -> int:
    """Application bootstrap function."""
    app = QApplication(sys.argv)
    try:
        window = FantasyCricketWindow()
    except DatabaseError as exc:
        QMessageBox.critical(None, "Startup Error", str(exc))
        return 1

    window.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
