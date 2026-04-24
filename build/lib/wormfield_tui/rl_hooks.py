"""RL exposure hooks for wormfield-tui.

Provides a headless adapter + state vector / reward / terminal helpers
so tui-rl can train on the centipede engine without Textual overhead.

State vector layout (flat float32, compact — NOT full grid):
    [0..5]    — player x/FIELD_W, player y/FIELD_H,
                bullet_present, bullet_x/W, bullet_y/H, respawn_norm
    [6..8]    — lives/3, wave/10, score/10000
    [9..11]   — spider present/x/y (normalized, 0 if absent)
    [12..14]  — flea present/x/y
    [15..17]  — scorpion present/x/y
    [18..20]  — mushroom_count/60, poisoned_count/20, segments_alive/20
    [21..40]  — nearest 5 centipede segments to the player: (rel_x, rel_y,
                is_head, plunging) — zeros if fewer
    [41..50]  — mushroom density per vertical band of 3 rows (10 bands)

Total: 51 floats. <500.

Reward per step:
    + score_delta / 100.0   (scaled)
    + 0.1 * (lives_gained)  rare bonus-life
    - 1.0 on life lost
    - 5.0 on game over
    - 0.001 per tick (time penalty)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:  # pragma: no cover
    from .engine import Engine

from .engine import FIELD_W, FIELD_H


STATE_LEN = 51


def state_vector(engine: "Engine") -> np.ndarray:
    v = np.zeros(STATE_LEN, dtype=np.float32)
    v[0] = engine.player_x / FIELD_W
    v[1] = engine.player_y / FIELD_H
    if engine.player_bullet is not None:
        v[2] = 1.0
        v[3] = engine.player_bullet.x / FIELD_W
        v[4] = engine.player_bullet.y / FIELD_H
    v[5] = engine.respawn_ticks / 20.0
    v[6] = engine.lives / 3.0
    v[7] = engine.wave / 10.0
    v[8] = engine.score / 10000.0
    if engine.spider is not None and engine.spider.alive:
        v[9] = 1.0; v[10] = engine.spider.x / FIELD_W; v[11] = engine.spider.y / FIELD_H
    if engine.flea is not None and engine.flea.alive:
        v[12] = 1.0; v[13] = engine.flea.x / FIELD_W; v[14] = engine.flea.y / FIELD_H
    if engine.scorpion is not None and engine.scorpion.alive:
        v[15] = 1.0; v[16] = engine.scorpion.x / FIELD_W; v[17] = engine.scorpion.y / FIELD_H
    v[18] = len(engine.mushrooms) / 60.0
    v[19] = sum(1 for m in engine.mushrooms.values() if m.poisoned) / 20.0

    # Collect all alive segments.
    all_segs = []
    for centi in engine.centipedes:
        for s in centi.alive_segments():
            all_segs.append(s)
    v[20] = len(all_segs) / 20.0

    # Nearest 5 segments by Manhattan distance to player.
    px, py = engine.player_x, engine.player_y
    all_segs.sort(key=lambda s: abs(s.x - px) + abs(s.y - py))
    for i, s in enumerate(all_segs[:5]):
        base = 21 + i * 4
        v[base + 0] = (s.x - px) / FIELD_W
        v[base + 1] = (s.y - py) / FIELD_H
        v[base + 2] = 1.0 if s.is_head else 0.0
        v[base + 3] = 1.0 if s.plunging else 0.0

    # Mushroom density per vertical band (10 bands of ~3 rows each).
    band_h = max(1, FIELD_H // 10)
    for m in engine.mushrooms.values():
        b = min(9, m.y // band_h)
        v[41 + b] += 1.0
    v[41:51] /= 10.0  # normalize

    return v


def state_vector_len() -> int:
    return STATE_LEN


def compute_reward(prev_score: int, prev_lives: int, prev_game_over: bool,
                   engine: "Engine") -> float:
    score_delta = engine.score - prev_score
    r = score_delta / 100.0
    lives_delta = engine.lives - prev_lives
    if lives_delta < 0:
        r += -1.0 * abs(lives_delta)
    elif lives_delta > 0:
        r += 0.1 * lives_delta
    if engine.game_over and not prev_game_over:
        r += -5.0
    r += -0.001
    return float(r)


def is_terminal(engine: "Engine") -> bool:
    return bool(engine.game_over)
