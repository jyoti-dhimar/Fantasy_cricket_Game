"""Comprehensive automated test suite for the Fantasy Cricket application."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from database import DatabaseError, DatabaseManager
from main import EvaluateTeamDialog, FantasyCricketWindow
from players import PlayerRepository
from scoring import (
    TeamScorer,
    calculate_batting_points,
    calculate_bowling_points,
    calculate_fielding_points,
    calculate_player_match_score,
)
from team_manager import TeamManager, TeamValidationError


class TestDatabase(unittest.TestCase):
    """Tests SQLite schema creation, PDF sample data seeding, and CRUD."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_cricket.db")
        self.db = DatabaseManager(self.db_path)
        self.db.initialize_database()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_tables_and_columns(self) -> None:
        conn = sqlite3.connect(self.db_path)
        try:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table';"
                ).fetchall()
            }
            self.assertEqual(tables, {"match", "stats", "teams"})

            match_cols = [
                row[1] for row in conn.execute("PRAGMA table_info(match);").fetchall()
            ]
            self.assertEqual(
                match_cols,
                [
                    "Player",
                    "Scored",
                    "Faced",
                    "Fours",
                    "Sixes",
                    "Bowled",
                    "Maiden",
                    "Given",
                    "Wkts",
                    "Catches",
                    "Stumping",
                    "RO",
                ],
            )

            stats_cols = [
                row[1] for row in conn.execute("PRAGMA table_info(stats);").fetchall()
            ]
            self.assertEqual(
                stats_cols, ["player", "matches", "runs", "100s", "50s", "value", "ctg"]
            )

            teams_cols = [
                row[1] for row in conn.execute("PRAGMA table_info(teams);").fetchall()
            ]
            self.assertEqual(teams_cols, ["name", "players", "value"])
        finally:
            conn.close()

    def test_sample_data_counts(self) -> None:
        self.assertEqual(len(self.db.get_all_players()), 15)
        self.assertEqual(len(self.db.get_players_by_category("BAT")), 5)
        self.assertEqual(len(self.db.get_players_by_category("BWL")), 4)
        self.assertEqual(len(self.db.get_players_by_category("AR")), 4)
        self.assertEqual(len(self.db.get_players_by_category("WK")), 2)

    def test_save_and_update_team(self) -> None:
        players = [
            "Kohli", "Yuvraj", "Rahane", "Rohit",
            "Axar", "Pandya", "Jadeja",
            "Dhawan", "Bhuwaneshwar", "Kartick",
            "Bumrah",
        ]
        self.db.save_team("TeamOne", players, 950)
        loaded = self.db.get_team("TeamOne")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["players"], players)
        self.assertEqual(loaded["value"], 950)

        # Update existing team
        self.db.save_team("TeamOne", players[:-1] + ["Umesh"], 1000)
        updated = self.db.get_team("TeamOne")
        self.assertEqual(updated["value"], 1000)
        self.assertIn("Umesh", updated["players"])

    def test_invalid_match_raises_error(self) -> None:
        with self.assertRaises(DatabaseError):
            self.db.get_match_performances_for_players(["Kohli"], match_name="Unknown")


class TestScoringRules(unittest.TestCase):
    """Tests batting, bowling, fielding rules and zero/boundary edge cases."""

    def test_batting_century_does_not_double_count_half_century(self) -> None:
        # 102 runs -> 51, century +10 (not +15), SR 104.08 -> +4, 8 fours -> +8, 2 sixes -> +4
        pts = calculate_batting_points(scored=102, faced=98, fours=8, sixes=2)
        self.assertEqual(pts, 77)

    def test_batting_half_century_and_sr_80_to_100(self) -> None:
        # 50 runs -> 25, half-century +5, SR = 50/55*100 = 90.91 -> +2
        pts = calculate_batting_points(scored=50, faced=55, fours=0, sixes=0)
        self.assertEqual(pts, 32)

    def test_batting_zero_balls_faced_safe(self) -> None:
        self.assertEqual(calculate_batting_points(0, 0, 0, 0), 0)

    def test_bowling_zero_overs_safe(self) -> None:
        self.assertEqual(calculate_bowling_points(bowled=0, given=0, wkts=0), 0)

    def test_bowling_five_wickets_and_economy_tiers(self) -> None:
        # 6 wkts -> 60 + 10 (5+ wkt bonus) = 70; 60 balls (10 overs), 45 runs -> econ 4.5 -> +4
        self.assertEqual(calculate_bowling_points(bowled=60, given=45, wkts=6), 74)
        # econ 1.5 (<2) -> +10; 3 wkts -> 30 + 5 = 35 -> total 45
        self.assertEqual(calculate_bowling_points(bowled=60, given=15, wkts=3), 45)
        # econ 3.0 (2 to 3.5) -> +7; 1 wkt -> 10 -> total 17
        self.assertEqual(calculate_bowling_points(bowled=60, given=30, wkts=1), 17)

    def test_fielding_points(self) -> None:
        self.assertEqual(calculate_fielding_points(catches=2, stumping=1, run_outs=1), 40)

    def test_kohli_match_score(self) -> None:
        row = {
            "Player": "Kohli",
            "Scored": 102,
            "Faced": 98,
            "Fours": 8,
            "Sixes": 2,
            "Bowled": 0,
            "Maiden": 0,
            "Given": 0,
            "Wkts": 0,
            "Catches": 0,
            "Stumping": 0,
            "RO": 1,
        }
        res = calculate_player_match_score(row)
        self.assertEqual(res.total_points, 87)


class TestTeamManager(unittest.TestCase):
    """Tests team creation, player limits, points budget, duplicates, and save/open."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_team.db")
        self.db = DatabaseManager(self.db_path)
        self.db.initialize_database()
        self.repo = PlayerRepository(self.db)
        self.manager = TeamManager(self.db, self.repo)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_team_composition_and_validation(self) -> None:
        self.manager.start_new_team("Champions")
        self.assertEqual(self.manager.points_available, 1000)

        # Valid 11-player team within 1000 points:
        # 4 BAT: Yuvraj(100), Rahane(100), Dhoni(75), Rohit(85) = 360
        # 3 BWL: Axar(100), Pandya(75), Jadeja(85) = 260
        # 3 AR:  Dhawan(85), Bhuwaneshwar(75), Kartick(75) = 235
        # 1 WK:  Bumrah(60) = 60 -> Total = 915
        for p in [
            "Yuvraj", "Rahane", "Dhoni", "Rohit",
            "Axar", "Pandya", "Jadeja",
            "Dhawan", "Bhuwaneshwar", "Kartick",
            "Bumrah",
        ]:
            self.manager.add_player(p)

        self.assertEqual(self.manager.points_used, 915)
        self.assertEqual(self.manager.points_available, 85)
        self.manager.save_current_team()

        # Reopen in fresh manager
        reopened = TeamManager(self.db, self.repo)
        reopened.open_team("Champions")
        self.assertEqual(reopened.points_used, 915)
        self.assertEqual(len(reopened.selected_players), 11)

        # Evaluate score
        scorer = TeamScorer(self.db)
        results, total = scorer.evaluate_team("Champions", "Match1")
        self.assertEqual(len(results), 11)
        self.assertGreater(total, 0)

    def test_duplicate_and_category_limits_and_budget(self) -> None:
        self.manager.start_new_team("TestErrors")
        self.manager.add_player("Bumrah")  # 1 WK
        with self.assertRaises(TeamValidationError):
            self.manager.add_player("Bumrah")  # Duplicate
        with self.assertRaises(TeamValidationError):
            self.manager.add_player("Umesh")  # 2nd WK disallowed

        # Cannot save incomplete team
        with self.assertRaises(TeamValidationError):
            self.manager.save_current_team()

        # Remove player refunds points
        self.manager.remove_player("Bumrah")
        self.assertEqual(self.manager.points_available, 1000)

        # Spend points near limit to test insufficient points guard
        # Kohli(120)+Yuvraj(100)+Rahane(100)+Rohit(85) = 405
        # Axar(100)+Kedar(90)+Jadeja(85) = 275 (680)
        # Ashwin(100)+Dhawan(85)+Bhuwaneshwar(75) = 260 (940 -> 60 left)
        for p in [
            "Kohli", "Yuvraj", "Rahane", "Rohit",
            "Axar", "Kedar", "Jadeja",
            "Ashwin", "Dhawan", "Bhuwaneshwar",
        ]:
            self.manager.add_player(p)
        self.assertEqual(self.manager.points_available, 60)
        with self.assertRaises(TeamValidationError):
            self.manager.add_player("Umesh")  # Costs 110 > 60 available


class TestPyQtGUI(unittest.TestCase):
    """Tests PyQt5 .ui loading, widget state, double-click add/remove, and evaluation dialog."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "gui_test.db")
        self.window = FantasyCricketWindow(db_path=self.db_path)

    def tearDown(self) -> None:
        self.window.close()
        self.temp_dir.cleanup()

    def test_initial_disabled_state_and_team_flow(self) -> None:
        self.assertFalse(self.window.rbBat.isEnabled())
        self.assertFalse(self.window.listAvailable.isEnabled())
        self.assertEqual(self.window.lblTeamName.text(), "Displayed Here")

        # Start new team directly via manager + refresh (mirrors on_new_team post-dialog)
        self.window._team_manager.start_new_team("Internshala11")
        self.window._set_selection_enabled(True)
        self.window.rbBat.setChecked(True)
        self.window._refresh_ui()

        self.assertTrue(self.window.rbBat.isEnabled())
        self.assertEqual(self.window.lblPointsAvailable.text(), "1000")
        self.assertEqual(self.window.listAvailable.count(), 5)  # 5 BAT players

        # Double-click first available batsman to add
        first_item = self.window.listAvailable.item(0)
        self.window._on_add_player_item(first_item)
        self.assertEqual(self.window.listSelected.count(), 1)
        self.assertEqual(self.window.listAvailable.count(), 4)
        self.assertEqual(self.window.lblBatCount.text(), "1")

        # Double-click selected player to remove
        selected_item = self.window.listSelected.item(0)
        self.window._on_remove_player_item(selected_item)
        self.assertEqual(self.window.listSelected.count(), 0)
        self.assertEqual(self.window.listAvailable.count(), 5)
        self.assertEqual(self.window.lblPointsAvailable.text(), "1000")

    def test_evaluate_dialog_calculation(self) -> None:
        for p in [
            "Yuvraj", "Rahane", "Dhoni", "Rohit",
            "Axar", "Pandya", "Jadeja",
            "Dhawan", "Bhuwaneshwar", "Kartick",
            "Bumrah",
        ]:
            self.window._team_manager.start_new_team("EvalTeam") if not self.window._team_manager.is_active else None
            self.window._team_manager.add_player(p)
        self.window._team_manager.save_current_team()

        dialog = EvaluateTeamDialog(
            self.window._db, self.window._scorer, parent=self.window
        )
        dialog.comboTeam.setCurrentText("EvalTeam")
        dialog.comboMatch.setCurrentText("Match1")
        dialog._on_calculate_score()

        self.assertEqual(dialog.listPlayers.count(), 11)
        self.assertEqual(dialog.listPoints.count(), 11)
        self.assertGreater(int(dialog.lblTotalScore.text()), 0)
        dialog.close()


if __name__ == "__main__":
    unittest.main()
