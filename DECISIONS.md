# centipede-tui — Design Decisions

Clean-room terminal port of Atari's 1981 arcade classic **Centipede**
(Dona Bailey / Ed Logg). Part of the `tui-games` batch. Records the
judgment calls made during construction so future readers understand
why this diverges from the simcity-tui / space-invaders-tui /
missile-command-tui reference layouts.

## 1. Licensing — clean-room reimplementation, no vendored assets

Centipede is Atari IP and has never been open-sourced. We do not
vendor any commercial assets (sprite ROMs, sample data, wave tables,
audio) from the 1981 arcade PCB or any subsequent port.

**Approach:** clean-room reconstruction from publicly documented design
(arcade service manuals, Computer Archeology's Centipede disassembly
notes, MAME driver source-level commentary, public write-ups of the
mushroom / split / poison mechanics — all consulted as design reference,
not code). Every character in this repo is our own. Where the original
design has become cultural shorthand (12-segment chain, split-on-hit,
mushroom forest, poison mushrooms, spider/flea/scorpion trio, wave
progression) we keep the beats because they're the iconic reference,
but the implementation is original.

**Consequence:** no `vendor/` binary. `make bootstrap` is a no-op with
a note. License: MIT (our code is original). A `NOTICE` file credits
Dona Bailey, Ed Logg, and Atari as the source of the design
inspiration.

## 2. Engine model — native Python, tick-driven

No SWIG, no subprocess, no external engine. The rules are small
(one player, a mushroom grid, one centipede chain, occasional
spider/flea/scorpion) and pure Python keeps snapshots, determinism,
and QA trivial — same call made for karateka-tui, space-invaders-tui,
missile-command-tui.

**Core loop:** `Engine.tick()` advances one simulation step at a fixed
60 ms cadence. Each game entity carries its own step cadence as a
countdown: the centipede steps when its per-segment timer elapses, the
spider when its movement timer elapses, etc. Wave difficulty scales
the timers so faster waves = shorter countdowns.

## 3. Playfield — 30 wide × 30 tall

Matches the brief. Mushroom forest is seeded with ~30-45 mushrooms
placed on a `rng` draw that avoids the **player zone** (bottom 5 rows)
and the top row. Mushrooms have 4 HP; a shot removes 1 HP; at 0 HP
the mushroom is destroyed. A poisoned mushroom (from the scorpion
pass) is rendered distinct and gives the centipede a "plunge vertical"
directive when touched.

Coordinates: (x, y), y grows **downward**. Player zone is
`y ∈ [PLAYER_ZONE_Y0, FIELD_H - 1]` where `PLAYER_ZONE_Y0 = FIELD_H - 5`.

## 4. Player — 4-direction movement, one bullet

Classic arcade: the shooter is locked to the bottom 5 rows and moves
in all 4 directions. A second fire keypress before the first bullet
leaves the top of the screen (or hits a mushroom / segment / enemy)
is a no-op — same one-bullet-on-screen rule as Space Invaders.

Firing direction is **always upward** regardless of facing (arcade
didn't have "face left"). The bullet is drawn as a vertical tick and
travels at 2 cells per tick.

## 5. Centipede — chain, split-on-hit, mushroom turn rule

The centipede starts as a chain of 12 segments in a single row near
the top. Head leads, body segments trail one step behind on the
"path history" — each tick each segment moves into the cell its
predecessor vacated. This is the canonical cellular-automaton style
used in every Centipede port we've read; it preserves the iconic
"snake" appearance without any per-segment AI.

**Turn rule.** The head walks horizontally. When it would move into
a mushroom, the edge of the field, or a poisoned mushroom cell, it:
1. Descends one row.
2. Reverses horizontal direction.
3. Clears poisoned-marker if that was the trigger (**except** if the
   mushroom was *poisoned* — see §7; then it plunges straight down
   until it reaches the player zone).

**Split-on-hit.** Shooting any body segment creates:
* a mushroom at the segment's (x, y) — iconic "the centipede drops
  mushrooms as it dies";
* two shorter centipedes — the segments *above* (toward the head)
  form one centipede with a new head at the segment closest to the
  hit; the segments *below* the hit spot (the tail fragment) become
  a new centipede with **head at the rearmost surviving segment**,
  facing the opposite horizontal direction. The hit segment itself
  dies.

Shooting the **head** simply drops the front segment (next segment
becomes new head) + spawns a mushroom at the hit spot.

**Wave wrap.** If all segments reach the bottom row, a new
centipede wave spawns (one centipede of n segments, higher speed)
and the player "survives but the invasion continues". Clearing
every segment advances to the next wave with more starting segments
/ higher speed.

## 6. Mushrooms — 4 HP, destroy / regenerate

Each mushroom has 4 HP. The rendered glyph changes per HP to signal
damage:
* 4 HP → `♣` full
* 3 HP → `♠` partial
* 2 HP → `♦` dented
* 1 HP → `˙` stub

Destroyed on the 4th shot. Destroyed mushrooms award 1 point.
Poisoned mushrooms are worth 5 points when destroyed.

## 7. Enemies — spider, flea, scorpion

All three spawn on a per-wave cadence; at least one always appears in
wave 1 (we land the **spider** in wave 1 since it's the most iconic
and matches the brief target). Flea and scorpion unlock in later
waves.

**Spider.** Bounces diagonally across the bottom half of the field,
occasionally eating mushrooms (clears the tile). Worth 300 / 600 /
900 pts based on distance from player when hit (close = more). Spawns
every ~500 ticks.

**Flea.** Plummets straight down from the top, leaving new mushrooms
in its wake (1 new mushroom every 3 cells). Triggered when the field
has too few mushrooms (< MIN_MUSHROOMS). Worth 200 pts. Takes 2
shots (HP=2).

**Scorpion.** Walks horizontally across a middle row, **poisoning**
every mushroom it passes through. A centipede that later touches a
poisoned mushroom plunges straight down through the forest to the
player zone (iconic Centipede mechanic). Worth 1000 pts. Spawns from
wave 2 onward.

## 8. Scoring, lives, waves

| event | points |
|---|---|
| body segment | 10 |
| head segment | 100 |
| mushroom destroyed | 1 |
| poisoned mushroom destroyed | 5 |
| flea | 200 |
| spider | 300 / 600 / 900 |
| scorpion | 1000 |

Lives: start with 3. A bullet hits the player → explode → respawn at
bottom-centre after a short lockout. Bonus life at 12000 pts
(arcade convention), capped at 6.

Wave clear: kill all centipede segments → next wave starts with
1 more segment in the head centipede, faster timers.

## 9. Game over conditions

Either:
1. Player runs out of lives, OR
2. (Optional classic) — the player is caught by a flea/spider at
   close range. Collision with any enemy costs 1 life.

## 10. Persistence

Stored in `$XDG_DATA_HOME/centipede-tui/state.json`:

    {
      "high_score": 45600,
      "sound_enabled": false
    }

High score is global. Autosave on game-over and on new high score.
No in-progress save — arcade games don't pause across sessions.

## 11. Keyboard bindings

| key | action |
|---|---|
| ← → ↑ ↓ or h j k l | move |
| space or f | fire |
| p or escape | pause |
| n | new game (at GAME OVER, from pause) |
| s | toggle sound |
| ? | help overlay |
| q | quit |

Arrow keys are `priority=True` on the App so they don't get eaten by
modal screens. Pause / help modals dismiss on any key; game-over
modal has explicit `n` = new game, `q` = quit.

## 12. Stage-7 phases implemented vs skipped

Following the `tui-game-build` skill's phased polish. For
centipede-tui we landed:

* **Phase A (UI beauty)** — per-entity 2-frame animation (centipede
  segments alternate body glyphs, mushrooms shift shading on HP
  change, spider legs flicker). Distinct colors per entity type.
  Background is near-black with a sparse grass-speckle pattern so
  the forest reads as a playfield, not a void.
* **Phase D (sound)** — synth tones for fire / mushroom-hit / segment-hit
  / enemy-kill / player-hit / wave-clear / game-over, off by default
  (`s` toggles; `CENTIPEDE_SOUND=1` pre-enables). Debounce at 80 ms.
* **Phase E (save/load)** — high-score persistence, HelpOverlay,
  PauseScreen, GameOverScreen modals.
* **Phase F (animation)** — 6 Hz frame counter drives segment-glyph swap,
  spider-leg swap, bullet wiggle.

Skipped with rationale:

* **Phase B (budget / graphs / overlays)** — no sim state worth graphing
  in a twitch shooter.
* **Phase C (agent REST API)** — action space is trivial (4 moves +
  fire + pause). Left as an open future exercise.
* **Phase G (LLM advisor)** — "shoot the centipede" doesn't need Claude.

## 13. Reference layout match

Package name `centipede_tui`. Files modeled on space-invaders-tui's
tick-driven engine + 2048-tui's app / tiles / screens / sounds split.
Tests: `qa.py` with Pilot scenarios, `perf.py` with bench targets.
