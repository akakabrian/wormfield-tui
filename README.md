# wormfield-tui

> Inspired by Centipede (1981, Atari). Trademarks belong to their respective owners. Unaffiliated fan project.

Fire. Split. Survive.

![Hero](screenshots/hero.svg)
![Gameplay](screenshots/gameplay.svg)
![End screen](screenshots/endscreen.svg)

## About
Twelve segments of insect descend the mushroom forest. Shoot a joint — it splits. Shoot a head — it turns. The spider bounces. The scorpion poisons. The flea rains more mushrooms on top of the whole mess. Clean-room terminal Centipede. Dona Bailey and Ed Logg would approve of the framerate.

## Screenshots
![Hero](screenshots/hero.svg)
![Gameplay](screenshots/gameplay.svg)
![End screen](screenshots/endscreen.svg)

## Install & Run
```bash
git clone https://github.com/akakabrian/wormfield-tui
cd wormfield-tui
make
make run
```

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

## Testing
```bash
make test       # QA harness
make playtest   # scripted critical-path run
make perf       # performance baseline
```

## License
MIT

## Built with
- [Textual](https://textual.textualize.io/) — the TUI framework
- [tui-game-build](https://github.com/akakabrian/tui-foundry) — shared build process
