"""Separate game-model contract, intentionally NOT_READY until independently validated."""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class GameProjection:
    game_id: int
    status: str = 'NOT_READY'
    expected_margin: Optional[float] = None
    expected_total: Optional[float] = None
    home_win_probability: Optional[float] = None
    blowout_probability: Optional[float] = None
    reason: str = 'Game model requires independent date-isolated validation; no minutes adjustment applied.'


def predict_game(game, team_features):
    """Future model consumes strictly pregame team features, independent of prop outputs."""
    return GameProjection(game['id'])
