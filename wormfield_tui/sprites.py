"""Sprites + pre-parsed styles for wormfield-tui.

Every entity renders as a single terminal cell. Styles are parsed once
at import time (Style.parse is measurable per-cell on the hot path).
"""
from __future__ import annotations

from rich.style import Style


# ---- centipede ---------------------------------------------------------

# Head glyph cycles each animation frame.
HEAD_FRAMES = ("●", "◉")
BODY_FRAMES = ("○", "◌")
HEAD_STYLE = Style.parse("bold rgb(255,120,140)")
BODY_STYLE = Style.parse("bold rgb(180,230,140)")

# ---- mushrooms ---------------------------------------------------------

# Glyph by HP (4 → 1). Index 0 = 1 HP (most damaged).
MUSHROOM_GLYPHS = ("˙", "♦", "♠", "♣")
MUSHROOM_STYLE = Style.parse("bold rgb(230,160,90)")
POISON_STYLE = Style.parse("bold rgb(220,90,220)")

# ---- player ------------------------------------------------------------

PLAYER_GLYPH = "▲"
PLAYER_STYLE = Style.parse("bold rgb(90,220,255)")
PLAYER_BULLET_GLYPH = "|"
PLAYER_BULLET_STYLE = Style.parse("bold rgb(255,240,120)")

# ---- enemies -----------------------------------------------------------

SPIDER_FRAMES = ("✶", "✷")
SPIDER_STYLE = Style.parse("bold rgb(240,90,90)")

FLEA_FRAMES = ("✦", "✧")
FLEA_STYLE = Style.parse("bold rgb(255,180,60)")

SCORPION_FRAMES = ("§", "¶")
SCORPION_STYLE = Style.parse("bold rgb(240,120,220)")

# ---- explosions --------------------------------------------------------

EXPLOSION_FRAMES = ("·", "✦", "✶", "✹", "✷", "✴")
EXPLOSION_STYLE = Style.parse("bold rgb(255,180,60)")

# ---- background --------------------------------------------------------

GRASS_STYLE = Style.parse("rgb(55,70,55)")
GRASS_GLYPH = "·"

FIELD_BG = Style.parse("on rgb(8,12,10)")
FIELD_BG_BLANK = " "

# Subtle different shade over the player zone so the player can tell
# where they're allowed to roam.
ZONE_BG = Style.parse("on rgb(12,18,22)")


def head_glyph(frame: int) -> str:
    return HEAD_FRAMES[frame & 1]


def body_glyph(frame: int) -> str:
    return BODY_FRAMES[frame & 1]


def spider_glyph(frame: int) -> str:
    return SPIDER_FRAMES[frame & 1]


def flea_glyph(frame: int) -> str:
    return FLEA_FRAMES[frame & 1]


def scorpion_glyph(frame: int) -> str:
    return SCORPION_FRAMES[frame & 1]


def mushroom_glyph(hp: int) -> str:
    """HP is 1..4; clamp then index into MUSHROOM_GLYPHS."""
    idx = max(0, min(3, hp - 1))
    return MUSHROOM_GLYPHS[idx]


def grass_at(x: int, y: int) -> bool:
    """Sparse grass-speckle pattern via prime-hash. ~0.6%."""
    return (x * 7 + y * 13 + x * y * 3) % 157 == 0
