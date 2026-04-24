"""Textual app for wormfield-tui."""
from __future__ import annotations

from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.strip import Strip
from textual.widget import Widget
from textual.widgets import Footer, Header, Static

from . import sprites
from . import state as state_mod
from .engine import (
    Engine,
    FIELD_H,
    FIELD_W,
    PLAYER_ZONE_Y0,
)
from .screens import GameOverScreen, HelpScreen, PauseScreen
from .sounds import Sounds


# ---- field render -------------------------------------------------------


class FieldView(Widget):
    """Renders the playfield each frame.

    Full-viewport redraw at animation + state-change cadence. Field is
    30×30, so a full redraw is 900 cells — cheap."""

    def __init__(self, engine: Engine) -> None:
        super().__init__()
        self.engine = engine
        self._frame = 0
        self._blank_cache: dict[int, str] = {}
        self._matrix_cache: (
            tuple[tuple, list[list[tuple[str, Style]]]] | None
        ) = None
        # Pre-compose grass-on-bg styles once; Style.__add__ allocates a
        # fresh instance each call, which fragments `is`-based run merging
        # in render_line and costs allocations on the hot paint path.
        self._grass_on_field = sprites.GRASS_STYLE + sprites.FIELD_BG
        self._grass_on_zone = sprites.GRASS_STYLE + sprites.ZONE_BG

    def field_pixel_size(self) -> tuple[int, int]:
        return FIELD_W, FIELD_H

    def _blank(self, n: int) -> str:
        s = self._blank_cache.get(n)
        if s is None:
            s = " " * n
            self._blank_cache[n] = s
        return s

    def _field_background(self, x: int, y: int) -> tuple[str, Style]:
        """Background glyph/style for an empty cell. Player zone is a
        slightly different shade; grass speckle scatters across both."""
        in_zone = y >= PLAYER_ZONE_Y0
        if sprites.grass_at(x, y):
            style = self._grass_on_zone if in_zone else self._grass_on_field
            return sprites.GRASS_GLYPH, style
        return sprites.FIELD_BG_BLANK, sprites.ZONE_BG if in_zone else sprites.FIELD_BG

    def _build_field_matrix(self) -> list[list[tuple[str, Style]]]:
        W, H = FIELD_W, FIELD_H
        grid: list[list[tuple[str, Style]]] = [
            [self._field_background(x, y) for x in range(W)]
            for y in range(H)
        ]
        e = self.engine
        frame = self._frame

        # Mushrooms.
        for m in e.mushrooms.values():
            if not (0 <= m.x < W and 0 <= m.y < H):
                continue
            glyph = sprites.mushroom_glyph(m.hp)
            style = sprites.POISON_STYLE if m.poisoned else sprites.MUSHROOM_STYLE
            grid[m.y][m.x] = (glyph, style)

        # Scorpion.
        if e.scorpion is not None and e.scorpion.alive:
            sc = e.scorpion
            if 0 <= sc.x < W and 0 <= sc.y < H:
                grid[sc.y][sc.x] = (sprites.scorpion_glyph(frame), sprites.SCORPION_STYLE)

        # Flea.
        if e.flea is not None and e.flea.alive:
            fl = e.flea
            if 0 <= fl.x < W and 0 <= fl.y < H:
                grid[fl.y][fl.x] = (sprites.flea_glyph(frame), sprites.FLEA_STYLE)

        # Spider.
        if e.spider is not None and e.spider.alive:
            sp = e.spider
            if 0 <= sp.x < W and 0 <= sp.y < H:
                grid[sp.y][sp.x] = (sprites.spider_glyph(frame), sprites.SPIDER_STYLE)

        # Centipede segments.
        for centi in e.centipedes:
            for seg in centi.alive_segments():
                if not (0 <= seg.x < W and 0 <= seg.y < H):
                    continue
                if seg.is_head:
                    grid[seg.y][seg.x] = (sprites.head_glyph(frame), sprites.HEAD_STYLE)
                else:
                    grid[seg.y][seg.x] = (sprites.body_glyph(frame), sprites.BODY_STYLE)

        # Player bullet.
        if e.player_bullet is not None:
            b = e.player_bullet
            if 0 <= b.x < W and 0 <= b.y < H:
                grid[b.y][b.x] = (
                    sprites.PLAYER_BULLET_GLYPH,
                    sprites.PLAYER_BULLET_STYLE,
                )

        # Player.
        if e.respawn_ticks == 0 and not e.game_over:
            if 0 <= e.player_x < W and 0 <= e.player_y < H:
                grid[e.player_y][e.player_x] = (
                    sprites.PLAYER_GLYPH,
                    sprites.PLAYER_STYLE,
                )

        # Explosions — drawn last (on top).
        for x, y, ttl, _kind in e.explosions:
            if 0 <= x < W and 0 <= y < H:
                fi = min(len(sprites.EXPLOSION_FRAMES) - 1, 6 - ttl)
                fi = max(0, fi)
                grid[y][x] = (sprites.EXPLOSION_FRAMES[fi], sprites.EXPLOSION_STYLE)

        return grid

    def render_line(self, y: int) -> Strip:
        width = self.size.width
        height = self.size.height
        field_w, field_h = self.field_pixel_size()
        off_x = max(0, (width - field_w) // 2)
        off_y = max(0, (height - field_h) // 2)

        if y < off_y or y >= off_y + field_h:
            return Strip([Segment(self._blank(width), sprites.FIELD_BG)], width)

        key = (self._frame, self.engine.tick_count,
               self.engine.player_x, self.engine.player_y,
               bool(self.engine.player_bullet),
               len(self.engine.mushrooms), field_w, field_h)
        cache = self._matrix_cache
        if cache is None or cache[0] != key:
            matrix = self._build_field_matrix()
            self._matrix_cache = (key, matrix)
        else:
            matrix = cache[1]

        row = matrix[y - off_y]
        segs: list[Segment] = []
        if off_x > 0:
            segs.append(Segment(self._blank(off_x), sprites.FIELD_BG))
        run_style = row[0][1]
        run_text = [row[0][0]]
        for i in range(1, field_w):
            glyph, style = row[i]
            if style is run_style:
                run_text.append(glyph)
            else:
                segs.append(Segment("".join(run_text), run_style))
                run_style = style
                run_text = [glyph]
        segs.append(Segment("".join(run_text), run_style))

        right_pad = width - off_x - field_w
        if right_pad > 0:
            segs.append(Segment(self._blank(right_pad), sprites.FIELD_BG))
        return Strip(segs, width)


# ---- status panel -------------------------------------------------------


class StatusPanel(Static):
    def __init__(self, engine: Engine) -> None:
        super().__init__()
        self.engine = engine
        self.border_title = "STATUS"
        self._last_snapshot: tuple | None = None

    def refresh_panel(self) -> None:
        snap = self.engine.snapshot()
        key = (snap["score"], snap["high_score"], snap["lives"],
               snap["wave"], snap["segments_alive"],
               snap["mushrooms"], snap["poisoned_mushrooms"],
               snap["paused"], snap["game_over"])
        if key == self._last_snapshot:
            return
        self._last_snapshot = key
        t = Text()
        t.append("Score     ", style="bold")
        t.append(f"{snap['score']:>8,}\n", style="bold rgb(240,200,100)")
        t.append("High      ", style="bold")
        t.append(f"{snap['high_score']:>8,}\n", style="bold rgb(240,200,100)")
        t.append("\n")
        t.append("Lives     ", style="bold")
        hearts = "♥ " * snap["lives"] if snap["lives"] > 0 else "—"
        t.append(f"{hearts:>8}\n", style="rgb(240,120,90)")
        t.append("Wave      ")
        t.append(f"{snap['wave']:>8}\n", style="bold rgb(120,210,230)")
        t.append("\n")
        t.append("Segments  ")
        t.append(f"{snap['segments_alive']:>8}\n", style="rgb(180,230,140)")
        t.append("Mushrooms ")
        t.append(f"{snap['mushrooms']:>8}\n", style="rgb(230,160,90)")
        if snap["poisoned_mushrooms"]:
            t.append("Poisoned  ")
            t.append(f"{snap['poisoned_mushrooms']:>8}\n", style="rgb(220,90,220)")
        t.append("\n")
        if snap["game_over"]:
            t.append("  GAME OVER  \n", style="bold white on rgb(180,40,40)")
            t.append("press [bold]n[/] for new game\n", style="dim")
        elif snap["paused"]:
            t.append("  PAUSED  \n", style="bold black on rgb(240,200,100)")
        else:
            t.append("← ↑ ↓ → move\n", style="dim")
            t.append("space fire\n", style="dim")
            t.append("p pause · s sound\n", style="dim")
            t.append("? help · q quit\n", style="dim")
        self.update(t)


class FlashBar(Static):
    def set_message(self, msg: str) -> None:
        self.update(Text.from_markup(msg))


# ---- app ---------------------------------------------------------------


class CentipedeApp(App):
    CSS_PATH = "tui.tcss"
    TITLE = "Centipede — Terminal"

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("n", "new_game", "New"),
        Binding("s", "toggle_sound", "Sound"),
        Binding("question_mark", "help", "Help"),
        Binding("p", "pause", "Pause", priority=True),
        Binding("escape", "pause", "Pause", show=False, priority=True),
        # Movement — priority so side-panels don't eat arrows.
        Binding("up",    "move(0,-1)", "↑", show=False, priority=True),
        Binding("down",  "move(0,1)",  "↓", show=False, priority=True),
        Binding("left",  "move(-1,0)", "←", show=False, priority=True),
        Binding("right", "move(1,0)",  "→", show=False, priority=True),
        Binding("k",     "move(0,-1)", "k", show=False, priority=True),
        Binding("j",     "move(0,1)",  "j", show=False, priority=True),
        Binding("h",     "move(-1,0)", "h", show=False, priority=True),
        Binding("l",     "move(1,0)",  "l", show=False, priority=True),
        Binding("space", "fire", "fire", show=False, priority=True),
        Binding("f",     "fire", "fire", show=False, priority=True),
    ]

    SIM_TICK = 0.060
    ANIM_TICK = 0.160

    def __init__(self) -> None:
        super().__init__()
        self._state = state_mod.load()
        self.engine = Engine()
        self.engine.high_score = int(self._state.get("high_score", 0))
        self.sounds = Sounds(enabled=bool(self._state.get("sound_enabled", False)))
        self.field_view = FieldView(self.engine)
        self.status_panel = StatusPanel(self.engine)
        self.flash_bar = FlashBar(" ", id="flash-bar")

        # Engine → sound wiring
        self.engine.on("fire_player",        lambda: self.sounds.play("fire"))
        self.engine.on("mushroom_destroyed", lambda m: self.sounds.play("mushroom_hit"))
        self.engine.on("segment_killed",
                       lambda s, h: self.sounds.play("head_hit" if h else "segment_hit"))
        self.engine.on("spider_killed",      lambda s: self.sounds.play("enemy_hit"))
        self.engine.on("flea_killed",        lambda f: self.sounds.play("enemy_hit"))
        self.engine.on("scorpion_killed",    lambda s: self.sounds.play("enemy_hit"))
        self.engine.on("player_hit",         lambda: self.sounds.play("player_hit"))
        self.engine.on("wave_clear",         lambda: self.sounds.play("wave"))
        self.engine.on("game_over",          lambda r: self.sounds.play("game_over"))
        self._game_over_shown = False

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="body"):
            with Vertical(id="field-col"):
                yield self.field_view
                yield self.flash_bar
            with Vertical(id="side"):
                yield self.status_panel
        yield Footer()

    async def on_mount(self) -> None:
        self.field_view.border_title = "WAVE 1"
        self.status_panel.refresh_panel()
        self._update_header()
        self._show_hint()
        self.set_interval(self.SIM_TICK, self._sim_tick)
        self.set_interval(self.ANIM_TICK, self._anim_pulse)

    def _sim_tick(self) -> None:
        self.engine.tick()
        self.field_view.refresh()
        self.status_panel.refresh_panel()
        self._update_header()
        if self.engine.game_over and not self._game_over_shown:
            self._game_over_shown = True
            self._save_state()
            self._show_game_over()

    def _anim_pulse(self) -> None:
        self.field_view._frame += 1
        self.field_view.refresh()

    # --- actions -------------------------------------------------------

    def action_move(self, dx: str, dy: str) -> None:
        self.engine.move_player(int(dx), int(dy))

    def action_fire(self) -> None:
        ok = self.engine.fire()
        if ok:
            self.flash_bar.set_message("[dim]firing…[/]")

    def action_pause(self) -> None:
        if self.engine.game_over:
            return
        if not self.engine.paused:
            self.engine.toggle_pause()
            self.status_panel.refresh_panel()
            self.push_screen(PauseScreen(), lambda _r: self._resume_pause())
        else:
            if isinstance(self.screen, PauseScreen):
                self.screen.dismiss(None)
            else:
                self._resume_pause()

    def _resume_pause(self) -> None:
        if self.engine.paused:
            self.engine.toggle_pause()
        self.status_panel.refresh_panel()
        self.flash_bar.set_message("[dim]resumed[/]")

    def action_new_game(self) -> None:
        self.engine.restart()
        self.engine.high_score = int(self._state.get("high_score", 0))
        self._game_over_shown = False
        while len(self.screen_stack) > 1:
            self.pop_screen()
        self.field_view.refresh()
        self.status_panel.refresh_panel()
        self.flash_bar.set_message("[bold green]NEW GAME[/]")
        self._update_header()

    def action_toggle_sound(self) -> None:
        if not self.sounds.available:
            self.flash_bar.set_message(
                "[red]no audio player[/] (install paplay / aplay / afplay)"
            )
            return
        on = self.sounds.toggle()
        self._state["sound_enabled"] = on
        state_mod.save(self._state)
        self.flash_bar.set_message(
            f"[bold {'green' if on else 'yellow'}]sound {'on' if on else 'off'}[/]"
        )

    def action_help(self) -> None:
        if len(self.screen_stack) > 1:
            return
        self.push_screen(HelpScreen())

    # --- helpers -------------------------------------------------------

    def _save_state(self) -> None:
        new_high = state_mod.record_high_score(self._state, self.engine.score)
        self._state["sound_enabled"] = self.sounds.enabled
        state_mod.save(self._state)
        self._new_high = new_high

    def _show_game_over(self) -> None:
        new_high = getattr(self, "_new_high", False)

        def _after(choice: str | None) -> None:
            if choice == "new":
                self.action_new_game()
            elif choice == "quit":
                self.exit()

        self.push_screen(
            GameOverScreen(
                score=self.engine.score,
                high_score=self.engine.high_score,
                reason=self.engine.game_over_reason or "Game over.",
                new_record=new_high,
            ),
            _after,
        )

    def _update_header(self) -> None:
        s = self.engine.snapshot()
        self.sub_title = (
            f"score {s['score']:,}  ·  hi {s['high_score']:,}  ·  "
            f"lives {s['lives']}  ·  wave {s['wave']}"
        )
        self.field_view.border_title = f"WAVE {s['wave']}"

    def _show_hint(self) -> None:
        self.flash_bar.set_message(
            "[dim]← ↑ ↓ → move · space fire · p pause · ? help[/]"
        )


# ---- RL hooks ----------------------------------------------------------

from . import rl_hooks as _rl_hooks  # noqa: E402


def _app_game_state_vector(self):
    return _rl_hooks.state_vector(self.engine)


def _app_game_reward(self, prev_score: int, prev_alive: bool) -> float:
    # Base TUIGymEnv calls with (prev_score, prev_alive); we track lives
    # via a cached snapshot on the app.
    prev_lives = getattr(self, "_rl_prev_lives", self.engine.lives)
    prev_go = getattr(self, "_rl_prev_game_over", False)
    r = _rl_hooks.compute_reward(prev_score, prev_lives, prev_go, self.engine)
    self._rl_prev_lives = self.engine.lives
    self._rl_prev_game_over = self.engine.game_over
    return r


def _app_is_terminal(self) -> bool:
    return _rl_hooks.is_terminal(self.engine)


def _app_reset_game(self) -> None:
    self.engine.restart()
    self._rl_prev_lives = self.engine.lives
    self._rl_prev_game_over = False


CentipedeApp.game_state_vector = _app_game_state_vector
CentipedeApp.game_reward = _app_game_reward
CentipedeApp.is_terminal = _app_is_terminal
CentipedeApp.reset_game = _app_reset_game


def run() -> None:
    app = CentipedeApp()
    try:
        app.run()
    finally:
        import sys
        sys.stdout.write(
            "\033[?1000l\033[?1002l\033[?1003l"
            "\033[?1006l\033[?1015l\033[?25h"
        )
        sys.stdout.flush()
