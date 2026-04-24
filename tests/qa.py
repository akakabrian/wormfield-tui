"""QA harness — drives CentipedeApp through Textual Pilot and asserts
on live engine state.

    python -m tests.qa            # run everything
    python -m tests.qa mushroom   # subset by substring
"""
from __future__ import annotations

import asyncio
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

import tempfile as _tempfile
os.environ["XDG_DATA_HOME"] = _tempfile.mkdtemp(prefix="centipede-qa-")

from wormfield_tui.app import CentipedeApp  # noqa: E402
from wormfield_tui.engine import (  # noqa: E402
    Bullet,
    Engine,
    FIELD_H,
    FIELD_W,
    Flea,
    Mushroom,
    PLAYER_ZONE_Y0,
    Scorpion,
    Segment,
    Spider,
)
from wormfield_tui import state as state_mod  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)


@dataclass
class Scenario:
    name: str
    fn: Callable[[CentipedeApp, "object"], Awaitable[None]]


# ---------- scenarios ----------


async def s_mount_clean(app, pilot):
    assert app.engine is not None
    assert app.field_view is not None
    assert app.status_panel is not None
    assert app.engine.lives == 3
    assert app.engine.wave == 1
    assert app.engine.score == 0
    # One centipede with 12 segments.
    assert len(app.engine.centipedes) == 1
    assert len(app.engine.centipedes[0].alive_segments()) == 12
    # Mushrooms present.
    assert len(app.engine.mushrooms) > 10


async def s_player_in_zone(app, pilot):
    """Player starts in the player zone (bottom 5 rows)."""
    e = app.engine
    assert e.player_y >= PLAYER_ZONE_Y0, (e.player_y, PLAYER_ZONE_Y0)


async def s_player_moves_four_directions(app, pilot):
    e = app.engine
    # Clear any mushrooms around start so motion isn't blocked.
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            e.mushrooms.pop((e.player_x + dx, e.player_y + dy), None)
    x0, y0 = e.player_x, e.player_y
    await pilot.press("left")
    await pilot.pause()
    assert e.player_x == x0 - 1
    await pilot.press("right")
    await pilot.pause()
    assert e.player_x == x0
    await pilot.press("up")
    await pilot.pause()
    assert e.player_y == y0 - 1
    await pilot.press("down")
    await pilot.pause()
    assert e.player_y == y0


async def s_player_clamped_to_zone(app, pilot):
    """Moving up past the zone top should clamp."""
    e = app.engine
    # Clear a column up through the zone.
    for y in range(PLAYER_ZONE_Y0 - 2, FIELD_H):
        e.mushrooms.pop((e.player_x, y), None)
    for _ in range(20):
        e.move_player(0, -1)
    assert e.player_y == PLAYER_ZONE_Y0, (e.player_y, PLAYER_ZONE_Y0)


async def s_mushroom_blocks_movement(app, pilot):
    e = app.engine
    # Place a mushroom directly to the left of player.
    e.mushrooms[(e.player_x - 1, e.player_y)] = Mushroom(
        x=e.player_x - 1, y=e.player_y, hp=4
    )
    x0 = e.player_x
    e.move_player(-1, 0)
    assert e.player_x == x0, "movement into mushroom should be blocked"


async def s_fire_spawns_one_bullet(app, pilot):
    e = app.engine
    assert e.player_bullet is None
    ok = e.fire()
    assert ok
    assert e.player_bullet is not None
    ok2 = e.fire()
    assert not ok2


async def s_bullet_damages_mushroom(app, pilot):
    """Shooting a mushroom once reduces hp by 1; destroyed at 0."""
    e = app.engine
    # Put a fresh 4hp mushroom in the player's column, just above them.
    target = (e.player_x, e.player_y - 3)
    e.mushrooms.pop(target, None)
    m = Mushroom(x=target[0], y=target[1], hp=4)
    e.mushrooms[target] = m
    e.player_bullet = Bullet(x=target[0], y=target[1] + 2, dy=-1)
    for _ in range(5):
        e.tick()
        if (target not in e.mushrooms) or (e.mushrooms[target].hp < 4):
            break
    assert target in e.mushrooms, "mushroom shouldn't be destroyed in one hit"
    assert e.mushrooms[target].hp == 3


async def s_mushroom_destroyed_after_four_hits(app, pilot):
    e = app.engine
    target = (e.player_x, 5)
    # Clear path.
    for y in range(4, e.player_y):
        e.mushrooms.pop((e.player_x, y), None)
    m = Mushroom(x=target[0], y=target[1], hp=4)
    e.mushrooms[target] = m
    for shot in range(4):
        e.player_bullet = Bullet(x=target[0], y=target[1] + 2, dy=-1)
        for _ in range(6):
            e.tick()
            if e.player_bullet is None:
                break
    assert target not in e.mushrooms, \
        f"mushroom should be destroyed after 4 hits (hp left: {e.mushrooms.get(target)})"


async def s_centipede_steps(app, pilot):
    """The centipede head should move each step period."""
    e = app.engine
    centi = e.centipedes[0]
    x0 = centi.alive_segments()[0].x
    # Run enough ticks to cover one step period.
    for _ in range(centi.step_timer + 2):
        e.tick()
    x1 = centi.alive_segments()[0].x
    assert x1 != x0, f"centipede head didn't move: {x0} → {x1}"


async def s_centipede_descends_at_edge(app, pilot):
    """When the head hits the right edge, it descends one row and
    flips direction."""
    e = app.engine
    # Clear all mushrooms so only edge triggers descent.
    e.mushrooms.clear()
    centi = e.centipedes[0]
    # Shove the head against the right wall.
    segs = centi.alive_segments()
    segs[0].x = FIELD_W - 1
    segs[0].dx = 1
    for i, s in enumerate(segs[1:], start=1):
        s.x = FIELD_W - 1 - i
        s.y = 0
        s.dx = 1
    y_before = segs[0].y
    dx_before = segs[0].dx
    centi.step_timer = 0
    e.tick()
    head = centi.alive_segments()[0]
    assert head.y == y_before + 1, f"didn't descend: y {y_before} → {head.y}"
    assert head.dx == -dx_before, "direction didn't flip"


async def s_centipede_turns_at_mushroom(app, pilot):
    """Placing a mushroom in the head's path should descend the head."""
    e = app.engine
    centi = e.centipedes[0]
    segs = centi.alive_segments()
    head = segs[0]
    # Clear mushrooms to isolate.
    e.mushrooms.clear()
    # Place one mushroom directly in the head's path.
    head.dx = 1
    block_x = head.x + 1
    if block_x >= FIELD_W:
        head.dx = -1
        block_x = head.x - 1
    e.mushrooms[(block_x, head.y)] = Mushroom(x=block_x, y=head.y, hp=4)
    y_before = head.y
    dx_before = head.dx
    centi.step_timer = 0
    e.tick()
    assert head.y == y_before + 1, "head should descend when mushroom blocks"
    assert head.dx == -dx_before, "direction should flip after mushroom turn"


async def s_bullet_kills_segment_and_splits(app, pilot):
    """Shooting a body segment creates a mushroom and splits the
    centipede into two chains."""
    e = app.engine
    centi = e.centipedes[0]
    segs = centi.alive_segments()
    # Freeze the centipede.
    centi.step_timer = 10_000
    # Pick a middle segment.
    target = segs[5]
    e.mushrooms.pop((target.x, target.y), None)
    # Place player bullet right on it.
    e.player_bullet = Bullet(x=target.x, y=target.y + 1, dy=-1)
    chains_before = len(e.centipedes)
    segs_before = len(segs)
    for _ in range(4):
        e.tick()
        if not target.alive:
            break
    assert not target.alive, "target segment should be dead"
    # A mushroom was dropped at the hit cell.
    assert (target.x, target.y) in e.mushrooms, "split should drop mushroom"
    # Total alive segments dropped by 1.
    total_alive = sum(len(c.alive_segments()) for c in e.centipedes)
    assert total_alive == segs_before - 1, \
        f"alive count wrong: {segs_before - 1} expected, got {total_alive}"
    # Two chains now (unless target was the tail).
    assert len(e.centipedes) == chains_before + 1, \
        f"expected split into 2 chains, got {len(e.centipedes)}"


async def s_bullet_kills_head(app, pilot):
    """Killing the head: next segment becomes new head, no split."""
    e = app.engine
    centi = e.centipedes[0]
    centi.step_timer = 10_000
    head = centi.alive_segments()[0]
    e.mushrooms.pop((head.x, head.y), None)
    e.player_bullet = Bullet(x=head.x, y=head.y + 1, dy=-1)
    for _ in range(4):
        e.tick()
        if not head.alive:
            break
    assert not head.alive
    # Remaining centipede(s) should still be one chain.
    assert len(e.centipedes) == 1
    # And the frontmost segment is now the head.
    new_head = e.centipedes[0].alive_segments()[0]
    assert new_head.is_head


async def s_spider_spawns_and_can_be_shot(app, pilot):
    e = app.engine
    e.spider = None
    e.spider_timer = 1
    e.tick()
    assert e.spider is not None, "spider should spawn when timer expires"
    # Put a bullet at the spider's cell.
    sp = e.spider
    score_before = e.score
    e.player_bullet = Bullet(x=sp.x, y=sp.y + 1, dy=-1)
    for _ in range(4):
        e.tick()
        if e.spider is None:
            break
    assert e.spider is None, "bullet didn't kill spider"
    assert e.score > score_before, "no points for spider kill"


async def s_flea_drops_mushrooms(app, pilot):
    """Spawning a flea and ticking should drop at least one mushroom
    as the flea descends."""
    e = app.engine
    # Force-spawn a flea at a clean column.
    clean_x = 15
    for y in range(FIELD_H):
        e.mushrooms.pop((clean_x, y), None)
    e.flea = Flea(x=clean_x, y=0, hp=2)
    before = len(e.mushrooms)
    for _ in range(60):
        e.tick()
        if e.flea is None:
            break
    after = len(e.mushrooms)
    assert after > before, f"flea didn't drop mushrooms: {before} → {after}"


async def s_scorpion_poisons_mushrooms(app, pilot):
    """Scorpion walking through a mushroom should mark it poisoned."""
    e = app.engine
    # Clear a row and place scorpion + a mushroom in its path.
    row_y = 10
    for x in range(FIELD_W):
        e.mushrooms.pop((x, row_y), None)
    e.mushrooms[(10, row_y)] = Mushroom(x=10, y=row_y, hp=4)
    e.scorpion = Scorpion(x=5, y=row_y, dx=1, step_timer=1)
    for _ in range(60):
        e.tick()
        m = e.mushrooms.get((10, row_y))
        if m is not None and m.poisoned:
            break
    m = e.mushrooms.get((10, row_y))
    assert m is not None and m.poisoned, "scorpion didn't poison mushroom"


async def s_poison_mushroom_triggers_plunge(app, pilot):
    """A centipede that touches a poisoned mushroom should plunge
    vertically."""
    e = app.engine
    e.mushrooms.clear()
    centi = e.centipedes[0]
    segs = centi.alive_segments()
    # Position head so there's a poisoned mushroom in front of it.
    for s in segs:
        s.plunging = False
    head = segs[0]
    head.x = 5
    head.y = 5
    head.dx = 1
    # Trim tail for simplicity.
    for i, s in enumerate(segs[1:], start=1):
        s.x = 5 - i
        s.y = 5
        s.dx = 1
    e.mushrooms[(6, 5)] = Mushroom(x=6, y=5, hp=4, poisoned=True)
    centi.step_timer = 0
    e.tick()
    # After the step, the head has descended one row and plunging is on.
    assert head.plunging, "head should be plunging after poison mushroom"


async def s_player_hit_decrements_lives(app, pilot):
    e = app.engine
    lives_before = e.lives
    # Spawn a spider on top of the player.
    e.spider = Spider(x=e.player_x, y=e.player_y, dx=1, dy=0, step_timer=1)
    for _ in range(5):
        e.tick()
        if e.lives < lives_before:
            break
    assert e.lives == lives_before - 1, \
        f"lives didn't drop: {lives_before} → {e.lives}"
    assert e.respawn_ticks > 0


async def s_three_deaths_game_over(app, pilot):
    e = app.engine
    for _ in range(3):
        e.respawn_ticks = 0
        e.spider = Spider(x=e.player_x, y=e.player_y, dx=1, dy=0, step_timer=1)
        # Tick until the spider hits.
        for _ in range(5):
            e.tick()
            if e.spider is None or e.respawn_ticks > 0:
                break
    assert e.game_over, "game over not triggered"
    assert e.lives == 0


async def s_wave_clears(app, pilot):
    """Killing all centipede segments advances the wave."""
    e = app.engine
    wave_before = e.wave
    for c in e.centipedes:
        for s in c.segments:
            s.alive = False
    e.tick()
    assert e.wave == wave_before + 1, f"wave didn't advance: {wave_before} → {e.wave}"
    assert len(e.centipedes) == 1
    assert len(e.centipedes[0].alive_segments()) > 0


async def s_pause_halts_sim(app, pilot):
    e = app.engine
    e.paused = True
    tick0 = e.tick_count
    for _ in range(5):
        e.tick()
    assert e.tick_count == tick0


async def s_help_screen_opens(app, pilot):
    from wormfield_tui.screens import HelpScreen
    await pilot.press("question_mark")
    await pilot.pause()
    assert isinstance(app.screen, HelpScreen)
    await pilot.press("escape")
    await pilot.pause()
    assert not isinstance(app.screen, HelpScreen)


async def s_gameover_screen_appears(app, pilot):
    from wormfield_tui.screens import GameOverScreen
    app.engine.lives = 1
    app.engine.respawn_ticks = 0
    app.engine.spider = Spider(
        x=app.engine.player_x, y=app.engine.player_y,
        dx=1, dy=0, step_timer=1,
    )
    # Drive sim ticks through the app so the modal push fires.
    for _ in range(8):
        app._sim_tick()
        await pilot.pause()
        if isinstance(app.screen, GameOverScreen):
            break
    assert isinstance(app.screen, GameOverScreen), \
        f"expected GameOverScreen, got {type(app.screen).__name__}"


async def s_high_score_persists(app, pilot):
    e = app.engine
    e.score = 9999
    e.lives = 1
    e.respawn_ticks = 0
    e.spider = Spider(x=e.player_x, y=e.player_y, dx=1, dy=0, step_timer=1)
    for _ in range(8):
        app._sim_tick()
        await pilot.pause()
        if e.game_over:
            break
    data = state_mod.load()
    assert int(data.get("high_score", 0)) >= 9999, data


async def s_field_renders_player(app, pilot):
    from wormfield_tui.sprites import PLAYER_GLYPH
    app.field_view.refresh()
    await pilot.pause()
    found = False
    for sy in range(app.field_view.size.height):
        strip = app.field_view.render_line(sy)
        text = "".join(seg.text for seg in list(strip))
        if PLAYER_GLYPH in text:
            found = True
            break
    assert found, "player glyph not rendered"


async def s_field_renders_centipede(app, pilot):
    app.field_view.refresh()
    await pilot.pause()
    glyphs = set()
    for sy in range(app.field_view.size.height):
        strip = app.field_view.render_line(sy)
        for seg in list(strip):
            glyphs.update(seg.text)
    from wormfield_tui import sprites
    expected = set(sprites.HEAD_FRAMES) | set(sprites.BODY_FRAMES)
    assert glyphs & expected, f"no centipede glyphs rendered (got: {glyphs})"


async def s_tile_styles_have_color(app, pilot):
    app.field_view.refresh()
    await pilot.pause()
    color_segs = 0
    for sy in range(app.field_view.size.height):
        strip = app.field_view.render_line(sy)
        for seg in list(strip):
            if seg.style and seg.style.color is not None:
                color_segs += 1
    assert color_segs > 10, f"too few coloured segments: {color_segs}"


async def s_bonus_life_awarded(app, pilot):
    e = app.engine
    lives_before = e.lives
    e.add_score(12000)
    assert e.lives == lives_before + 1
    # Only once.
    e.add_score(500)
    assert e.lives == lives_before + 1


async def s_sound_toggle_roundtrip(app, pilot):
    from wormfield_tui.sounds import Sounds
    s = Sounds(enabled=False)
    assert not s.enabled
    calls: list[str] = []
    s._test_hook = lambda name, path: calls.append(name)
    s.play("fire")
    assert calls == []
    toggled = s.toggle()
    if not s.available:
        return
    assert toggled is True
    s.play("fire")
    assert calls == ["fire"]


async def s_snapshot_shape(app, pilot):
    snap = app.engine.snapshot()
    for key in ("tick", "score", "high_score", "lives", "wave",
                "player", "segments_alive", "centipedes", "mushrooms",
                "poisoned_mushrooms", "player_bullet", "spider", "flea",
                "scorpion", "game_over", "paused"):
        assert key in snap, f"missing key: {key}"


SCENARIOS: list[Scenario] = [
    Scenario("mount_clean", s_mount_clean),
    Scenario("player_in_zone", s_player_in_zone),
    Scenario("player_moves_four_directions", s_player_moves_four_directions),
    Scenario("player_clamped_to_zone", s_player_clamped_to_zone),
    Scenario("mushroom_blocks_movement", s_mushroom_blocks_movement),
    Scenario("fire_spawns_one_bullet", s_fire_spawns_one_bullet),
    Scenario("bullet_damages_mushroom", s_bullet_damages_mushroom),
    Scenario("mushroom_destroyed_after_four_hits", s_mushroom_destroyed_after_four_hits),
    Scenario("centipede_steps", s_centipede_steps),
    Scenario("centipede_descends_at_edge", s_centipede_descends_at_edge),
    Scenario("centipede_turns_at_mushroom", s_centipede_turns_at_mushroom),
    Scenario("bullet_kills_segment_and_splits", s_bullet_kills_segment_and_splits),
    Scenario("bullet_kills_head", s_bullet_kills_head),
    Scenario("spider_spawns_and_can_be_shot", s_spider_spawns_and_can_be_shot),
    Scenario("flea_drops_mushrooms", s_flea_drops_mushrooms),
    Scenario("scorpion_poisons_mushrooms", s_scorpion_poisons_mushrooms),
    Scenario("poison_mushroom_triggers_plunge", s_poison_mushroom_triggers_plunge),
    Scenario("player_hit_decrements_lives", s_player_hit_decrements_lives),
    Scenario("three_deaths_game_over", s_three_deaths_game_over),
    Scenario("wave_clears", s_wave_clears),
    Scenario("pause_halts_sim", s_pause_halts_sim),
    Scenario("help_screen_opens", s_help_screen_opens),
    Scenario("gameover_screen_appears", s_gameover_screen_appears),
    Scenario("high_score_persists", s_high_score_persists),
    Scenario("field_renders_player", s_field_renders_player),
    Scenario("field_renders_centipede", s_field_renders_centipede),
    Scenario("tile_styles_have_color", s_tile_styles_have_color),
    Scenario("bonus_life_awarded", s_bonus_life_awarded),
    Scenario("sound_toggle_roundtrip", s_sound_toggle_roundtrip),
    Scenario("snapshot_shape", s_snapshot_shape),
]


async def run_one(scn: Scenario) -> tuple[str, bool, str]:
    app = CentipedeApp()
    try:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            try:
                await scn.fn(app, pilot)
            except AssertionError as e:
                app.save_screenshot(str(OUT / f"{scn.name}.FAIL.svg"))
                return (scn.name, False, f"AssertionError: {e}")
            except Exception as e:
                app.save_screenshot(str(OUT / f"{scn.name}.ERROR.svg"))
                return (scn.name, False,
                        f"{type(e).__name__}: {e}\n{traceback.format_exc()}")
            app.save_screenshot(str(OUT / f"{scn.name}.PASS.svg"))
            return (scn.name, True, "")
    except Exception as e:
        return (scn.name, False,
                f"harness error: {type(e).__name__}: {e}\n"
                f"{traceback.format_exc()}")


async def main(pattern: str | None = None) -> int:
    scenarios = [s for s in SCENARIOS if not pattern or pattern in s.name]
    if not scenarios:
        print(f"no scenarios match {pattern!r}")
        return 2
    results = []
    for scn in scenarios:
        name, ok, msg = await run_one(scn)
        mark = "\033[32m✓\033[0m" if ok else "\033[31m✗\033[0m"
        print(f"  {mark} {name}")
        if not ok:
            for line in msg.splitlines():
                print(f"      {line}")
        results.append((name, ok, msg))
    passed = sum(1 for _, ok, _ in results if ok)
    failed = len(results) - passed
    print(f"\n{passed}/{len(results)} passed, {failed} failed")
    return failed


if __name__ == "__main__":
    pattern = sys.argv[1] if len(sys.argv) > 1 else None
    sys.exit(asyncio.run(main(pattern)))
