"""Modal screens — help, pause, game-over.

Priority=True App bindings (movement / fire) beat modal bindings. We
stick to non-conflicting keys inside modals (q, n, escape, letters).
"""
from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static


HELP_TEXT = (
    "[bold rgb(240,200,100)]CENTIPEDE — terminal edition[/]\n\n"
    "[bold]Goal[/]  clear the centipede before it reaches you.\n"
    "      you have 3 lives and a very slow shooter.\n\n"
    "[bold]Keys[/]\n"
    "  ← ↑ ↓ → or h j k l    move (player zone = bottom 5 rows)\n"
    "  space / f             fire (one bullet on-screen)\n"
    "  p / escape            pause\n"
    "  n                     new game (at GAME OVER)\n"
    "  s                     toggle synth sounds\n"
    "  ?                     this help\n"
    "  q                     quit\n\n"
    "[bold]Scoring[/]\n"
    "  body segment   [rgb(180,230,140)]○[/]     10\n"
    "  head segment   [rgb(255,120,140)]●[/]    100\n"
    "  mushroom       [rgb(230,160,90)]♣[/]      1 (5 if poisoned)\n"
    "  flea           [rgb(255,180,60)]✦[/]    200\n"
    "  spider         [rgb(240,90,90)]✶[/]    300 / 600 / 900\n"
    "  scorpion       [rgb(240,120,220)]§[/]   1000\n\n"
    "[bold]Classic quirks[/]  shooting a body segment splits the\n"
    "centipede in two and drops a mushroom. Scorpions poison\n"
    "mushrooms; a centipede that touches a poisoned mushroom\n"
    "plunges straight down to you.\n\n"
    "[dim]press any key to dismiss[/]"
)


class HelpScreen(ModalScreen[None]):
    BINDINGS = [
        Binding("escape", "dismiss", "close"),
        Binding("q", "dismiss", "close"),
        Binding("question_mark", "dismiss", "close"),
    ]

    def compose(self) -> ComposeResult:
        with Vertical(id="help-body"):
            yield Static(HELP_TEXT, id="help-content")

    def on_key(self, event) -> None:
        self.dismiss(None)


class PauseScreen(ModalScreen[None]):
    """Pause overlay. Driven by App.action_pause — don't add local
    bindings that compete with priority=True app bindings."""

    def compose(self) -> ComposeResult:
        with Vertical(id="pause-body"):
            yield Static(
                "[bold rgb(240,200,100)]— PAUSED —[/]\n\n"
                "[dim]press p or escape to resume[/]",
                id="pause-content",
            )


class GameOverScreen(ModalScreen[str]):
    BINDINGS = [
        Binding("n", "new_game", "new game"),
        Binding("q", "quit_game", "quit"),
        Binding("escape", "quit_game", "quit"),
    ]

    def __init__(self, score: int, high_score: int, reason: str,
                 new_record: bool) -> None:
        super().__init__()
        self._score = score
        self._high = high_score
        self._reason = reason
        self._new_record = new_record

    def compose(self) -> ComposeResult:
        record = (" [bold rgb(255,240,120)]NEW HIGH SCORE![/]\n"
                  if self._new_record else "\n")
        with Vertical(id="gameover-body"):
            yield Static(
                f"[bold rgb(240,90,90)]GAME OVER[/]\n"
                f"[dim]{self._reason}[/]\n\n"
                f"Final score: [bold rgb(240,200,100)]{self._score:,}[/]\n"
                f"High score:  [bold rgb(240,200,100)]{self._high:,}[/]\n"
                f"{record}\n"
                f"press [bold]n[/] for a new game · [bold]q[/] to quit",
                id="gameover-content",
            )

    def action_new_game(self) -> None:
        self.dismiss("new")

    def action_quit_game(self) -> None:
        self.dismiss("quit")
