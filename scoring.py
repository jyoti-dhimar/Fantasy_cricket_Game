"""Fantasy Cricket match scoring engine.

Implements all batting, bowling, and fielding rules specified in the project PDF
while avoiding double-counting of overlapping tiers and safely handling zero
balls faced or zero balls bowled.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from database import DatabaseManager


@dataclass(frozen=True)
class PlayerScoreResult:
    """Breakdown of a player's fantasy points for a match."""

    player_name: str
    batting_points: int
    bowling_points: int
    fielding_points: int
    total_points: int


def calculate_batting_points(
    scored: int, faced: int, fours: int, sixes: int
) -> int:
    """Calculate batting fantasy points for a single innings.

    Rules:
    - 1 point for every 2 runs scored
    - 5 points for a half-century (50-99) OR 10 points for a century (100+)
    - Strike rate = (scored / faced) * 100 when faced > 0:
        * 2 points for 80 <= strike_rate <= 100
        * 4 points for strike_rate > 100
    - 1 point per four, 2 points per six
    """
    points = scored // 2

    if scored >= 100:
        points += 10
    elif scored >= 50:
        points += 5

    if faced > 0:
        strike_rate = (scored / faced) * 100.0
        if strike_rate > 100.0:
            points += 4
        elif 80.0 <= strike_rate <= 100.0:
            points += 2

    points += fours * 1
    points += sixes * 2
    return points


def calculate_bowling_points(bowled: int, given: int, wkts: int) -> int:
    """Calculate bowling fantasy points for a single innings.

    Rules:
    - 10 points for each wicket
    - 5 points for 3-4 wickets OR 10 points for 5+ wickets
    - Economy rate = given / (bowled / 6) when bowled > 0:
        * 10 points for economy < 2.0
        * 7 points for 2.0 <= economy <= 3.5
        * 4 points for 3.5 < economy <= 4.5
    """
    points = wkts * 10

    if wkts >= 5:
        points += 10
    elif wkts >= 3:
        points += 5

    if bowled > 0:
        overs = bowled / 6.0
        economy_rate = given / overs
        if economy_rate < 2.0:
            points += 10
        elif 2.0 <= economy_rate <= 3.5:
            points += 7
        elif 3.5 < economy_rate <= 4.5:
            points += 4

    return points


def calculate_fielding_points(catches: int, stumping: int, run_outs: int) -> int:
    """Calculate fielding fantasy points (10 points each for catch, stumping, run out)."""
    return (catches + stumping + run_outs) * 10


def calculate_player_match_score(match_row: Dict[str, object]) -> PlayerScoreResult:
    """Calculate total fantasy score and category breakdown from a match table row."""
    batting = calculate_batting_points(
        scored=int(match_row.get("Scored", 0)),
        faced=int(match_row.get("Faced", 0)),
        fours=int(match_row.get("Fours", 0)),
        sixes=int(match_row.get("Sixes", 0)),
    )
    bowling = calculate_bowling_points(
        bowled=int(match_row.get("Bowled", 0)),
        given=int(match_row.get("Given", 0)),
        wkts=int(match_row.get("Wkts", 0)),
    )
    fielding = calculate_fielding_points(
        catches=int(match_row.get("Catches", 0)),
        stumping=int(match_row.get("Stumping", 0)),
        run_outs=int(match_row.get("RO", 0)),
    )
    return PlayerScoreResult(
        player_name=str(match_row.get("Player", "")),
        batting_points=batting,
        bowling_points=bowling,
        fielding_points=fielding,
        total_points=batting + bowling + fielding,
    )


class TeamScorer:
    """Evaluates saved fantasy teams against match performance data."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self._db = db_manager

    def evaluate_team(
        self, team_name: str, match_name: str = "Match1"
    ) -> tuple[List[PlayerScoreResult], int]:
        """Return per-player score results and total fantasy score for a saved team."""
        team = self._db.get_team(team_name)
        if not team:
            raise ValueError(f"Team '{team_name}' does not exist.")

        player_names: List[str] = team["players"]
        match_data = self._db.get_match_performances_for_players(
            player_names, match_name=match_name
        )

        results: List[PlayerScoreResult] = []
        total_score = 0

        for player_name in player_names:
            row = match_data.get(player_name)
            if row is None:
                score_result = PlayerScoreResult(
                    player_name=player_name,
                    batting_points=0,
                    bowling_points=0,
                    fielding_points=0,
                    total_points=0,
                )
            else:
                score_result = calculate_player_match_score(row)
            results.append(score_result)
            total_score += score_result.total_points

        return results, total_score
