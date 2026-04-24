"""Scripted end-to-end playtest — drives CentipedeApp through Pilot to
exercise the happy-path user journey in one run:

  * Boot clean (wave 1, 12 segments, score 0, 3 lives)
  * Move the shooter in four directions
  * Fire a bullet (space)
  * Force a bullet onto a body segment and verify split-on-hit
  * Toggle pause and confirm sim halts, then resume
  * Quit cleanly

Writes `tests/out/playtest.PASS.svg` (or `.FAIL.svg`) and exits non-zero
on failure. Intended as a smoke-run you can eyeball after any polish.

    python -m tests.playtest
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import traceback
from pathlib import Path

# Redirect persistence to a temp dir — don't clobber real state.
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(prefix="centipede-playtest-")

from wormfield_tui.app import CentipedeApp  # noqa: E402
from wormfield_tui.engine import Bullet, STARTING_SEGMENTS  # noqa: E402

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)


async def play(app: CentipedeApp, pilot) -> None:
    e = app.engine

    # --- boot sanity --------------------------------------------------
    assert e.wave == 1, f"wave should be 1, got {e.wave}"
    assert e.score == 0, f"score should be 0, got {e.score}"
    assert e.lives == 3, f"lives should be 3, got {e.lives}"
    assert len(e.centipedes) == 1
    assert len(e.centipedes[0].alive_segments()) == STARTING_SEGMENTS

    # --- move shooter in four directions -----------------------------
    # Clear any mushrooms around the shooter so motion isn't blocked.
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            e.mushrooms.pop((e.player_x + dx, e.player_y + dy), None)
    x0, y0 = e.player_x, e.player_y

    await pilot.press("left")
    await pilot.pause()
    assert e.player_x == x0 - 1, (x0, e.player_x)

    await pilot.press("right")
    await pilot.press("right")
    await pilot.pause()
    assert e.player_x == x0 + 1, (x0, e.player_x)

    await pilot.press("up")
    await pilot.pause()
    assert e.player_y == y0 - 1, (y0, e.player_y)

    await pilot.press("down")
    await pilot.pause()
    assert e.player_y == y0, (y0, e.player_y)

    # --- fire a bullet -----------------------------------------------
    # Engine ticks may sweep an earlier bullet off-screen; wait for a
    # clean slot so the keypress deterministically spawns one.
    for _ in range(10):
        if e.player_bullet is None:
            break
        await pilot.pause()
    assert e.player_bullet is None, "bullet slot should be empty before fire"
    await pilot.press("space")
    await pilot.pause()
    assert e.player_bullet is not None, "space should spawn a player bullet"

    # --- split a centipede on a body hit -----------------------------
    centi = e.centipedes[0]
    centi.step_timer = 10_000  # freeze march during the test
    segs = centi.alive_segments()
    target = segs[5]  # middle-ish body segment
    e.mushrooms.pop((target.x, target.y), None)
    segs_before = len(segs)
    chains_before = len(e.centipedes)
    score_before = e.score

    # Drop a bullet right on the target.
    e.player_bullet = Bullet(x=target.x, y=target.y + 1, dy=-1)
    for _ in range(6):
        e.tick()
        if not target.alive:
            break

    assert not target.alive, "body segment should be killed"
    assert (target.x, target.y) in e.mushrooms, \
        "a mushroom should drop where the segment died"
    total_alive = sum(len(c.alive_segments()) for c in e.centipedes)
    assert total_alive == segs_before - 1, \
        f"alive count wrong: expected {segs_before - 1}, got {total_alive}"
    assert len(e.centipedes) == chains_before + 1, \
        f"expected split into 2 chains, got {len(e.centipedes)}"
    assert e.score > score_before, "score should rise after a body kill"

    # --- pause halts sim ---------------------------------------------
    tick_before = e.tick_count
    await pilot.press("p")
    await pilot.pause()
    assert e.paused, "p should pause the engine"
    await asyncio.sleep(app.SIM_TICK * 3)
    await pilot.pause()
    assert e.tick_count == tick_before, \
        f"ticks advanced while paused: {tick_before} → {e.tick_count}"

    # --- resume (priority-app `p` dismisses the modal) ----------------
    from wormfield_tui.screens import PauseScreen
    assert isinstance(app.screen, PauseScreen), \
        f"expected PauseScreen, got {type(app.screen).__name__}"
    await pilot.press("p")
    for _ in range(5):
        await pilot.pause()
    assert not isinstance(app.screen, PauseScreen), \
        "PauseScreen did not dismiss"
    assert not e.paused, "unpause should release the engine"


async def main() -> int:
    app = CentipedeApp()
    try:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            try:
                await play(app, pilot)
            except AssertionError as e:
                app.save_screenshot(str(OUT / "playtest.FAIL.svg"))
                print(f"\033[31mFAIL\033[0m  {e}")
                return 1
            except Exception as e:
                app.save_screenshot(str(OUT / "playtest.ERROR.svg"))
                print(f"\033[31mERROR\033[0m  {type(e).__name__}: {e}")
                traceback.print_exc()
                return 2
            app.save_screenshot(str(OUT / "playtest.PASS.svg"))
            print("\033[32mPASS\033[0m  playtest completed cleanly")
            return 0
    except Exception as e:
        print(f"\033[31mHARNESS ERROR\033[0m  {type(e).__name__}: {e}")
        traceback.print_exc()
        return 3


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
