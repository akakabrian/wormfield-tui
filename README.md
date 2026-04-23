# centipede-tui

Terminal **Centipede** — clean-room tribute to Atari's 1981 arcade
classic, built with [Textual](https://textual.textualize.io/).

Features:

- 30×30 playfield with randomly seeded mushroom forest
- 12-segment centipede chain winding down the screen
- **Split-on-hit** — shoot the middle, get two shorter centipedes and
  a fresh mushroom where the body died
- 4-HP mushrooms with per-HP damage glyphs
- 4-direction player movement (locked to bottom 5 rows)
- One-bullet-on-screen arcade rule
- Spider (bouncing, eats mushrooms, 300/600/900 pts by distance)
- Flea (plummets straight down, drops mushrooms, takes 2 shots)
- Scorpion (poisons mushrooms → centipede plunges vertically)
- Wave progression — more segments, faster march
- Score / lives / wave / persistent high-score
- Synth sounds (off by default, toggle with `s`)
- Pause + help + game-over modals
- QA harness with Textual `Pilot`

See `DECISIONS.md` for design rationale and the clean-room stance.

## Run

```bash
make all      # create venv, install
make run      # launch
make test     # run the QA suite
make perf     # benchmark
```

Or directly: `python centipede.py`.

## Controls

| key | action |
|---|---|
| ← ↑ ↓ → or h j k l | move (bottom 5 rows) |
| space or f | fire |
| p or escape | pause |
| n | new game (at GAME OVER) |
| s | toggle sound |
| ? | help |
| q | quit |

## License

MIT for our code — clean-room reimplementation. "Centipede" remains
the property of Atari Interactive, Inc. See `NOTICE`.
