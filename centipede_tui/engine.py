"""Centipede engine — pure Python, tick-driven.

Modeled on space-invaders-tui's ``Engine``: a fixed tick, a pub/sub
event bus, all game logic in ``tick()``. See DECISIONS.md.

Coordinates are (x, y) with y growing downward. The play-area is
``FIELD_W`` columns wide by ``FIELD_H`` rows tall.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any, Callable


# ---- field dimensions --------------------------------------------------

FIELD_W = 30
FIELD_H = 30
PLAYER_ZONE_Y0 = FIELD_H - 5   # top row of the player zone (y=25)

# ---- centipede ---------------------------------------------------------

STARTING_SEGMENTS = 12
CENTI_BASE_PERIOD = 6           # ticks between centipede steps at wave 1

# ---- mushrooms ---------------------------------------------------------

MUSHROOM_MAX_HP = 4
MIN_MUSHROOMS = 12              # below this, fleas start spawning
INITIAL_MUSHROOMS = 40

# ---- player ------------------------------------------------------------

PLAYER_BULLET_SPEED = 2         # cells per tick
RESPAWN_TICKS = 20              # lock-out after death (~1.2 s at 60 ms)
BONUS_AT = 12000

# ---- spider / flea / scorpion ------------------------------------------

SPIDER_PERIOD = 4               # ticks between spider moves
SPIDER_SPAWN_INTERVAL = 500     # ticks between spider appearances
FLEA_PERIOD = 3                 # ticks between flea moves (fast!)
FLEA_SPAWN_INTERVAL = 600
SCORPION_PERIOD = 5
SCORPION_SPAWN_INTERVAL = 900   # unlocks from wave 2

# ---- scoring -----------------------------------------------------------

POINTS_BODY = 10
POINTS_HEAD = 100
POINTS_MUSHROOM = 1
POINTS_POISON_MUSHROOM = 5
POINTS_FLEA = 200
POINTS_SPIDER_NEAR = 900
POINTS_SPIDER_MID = 600
POINTS_SPIDER_FAR = 300
POINTS_SCORPION = 1000


# ---- dataclasses -------------------------------------------------------


@dataclass
class Mushroom:
    """A mushroom occupies one cell. hp counts down from 4."""
    x: int
    y: int
    hp: int = MUSHROOM_MAX_HP
    poisoned: bool = False


@dataclass
class Segment:
    """One centipede body piece. `dx` is ±1 horizontal direction."""
    x: int
    y: int
    dx: int = 1
    is_head: bool = False
    plunging: bool = False          # set by poison mushroom touch
    alive: bool = True


@dataclass
class Centipede:
    """A chain of segments. The head is segments[0]."""
    segments: list[Segment] = field(default_factory=list)
    step_timer: int = CENTI_BASE_PERIOD

    def alive_segments(self) -> list[Segment]:
        return [s for s in self.segments if s.alive]


@dataclass
class Bullet:
    x: int
    y: int
    dy: int = -1                    # -1 = upward (player)


@dataclass
class Spider:
    x: int
    y: int
    dx: int = 1
    dy: int = 1
    alive: bool = True
    step_timer: int = SPIDER_PERIOD
    eat_timer: int = 20


@dataclass
class Flea:
    x: int
    y: int
    hp: int = 2
    alive: bool = True
    step_timer: int = FLEA_PERIOD
    drop_counter: int = 0


@dataclass
class Scorpion:
    x: int
    y: int
    dx: int = 1
    alive: bool = True
    step_timer: int = SCORPION_PERIOD


@dataclass
class Notification:
    kind: str
    text: str


# ---- engine ------------------------------------------------------------


class Engine:
    """Centipede game state + tick loop.

    Events:
      * 'tick' ()
      * 'segment_killed' (Segment, is_head)
      * 'mushroom_destroyed' (Mushroom)
      * 'player_hit' ()
      * 'spider_killed' (Spider)
      * 'flea_killed' (Flea)
      * 'scorpion_killed' (Scorpion)
      * 'wave_clear' ()
      * 'game_over' (reason)
      * 'bonus_life' ()
      * 'notify' (Notification)
      * 'fire_player' ()
    """

    def __init__(self, seed: int | None = None) -> None:
        self.rng = random.Random(seed)
        self.tick_count = 0

        # Score / lives / wave
        self.score = 0
        self.high_score = 0
        self.lives = 3
        self.wave = 1
        self.bonus_at = BONUS_AT
        self.bonus_awarded = False

        # Terminal flags
        self.game_over = False
        self.game_over_reason: str | None = None
        self.paused = False

        # Mushrooms indexed by (x, y) for O(1) lookup.
        self.mushrooms: dict[tuple[int, int], Mushroom] = {}

        # Centipede chains.
        self.centipedes: list[Centipede] = []

        # Player
        self.player_x = FIELD_W // 2
        self.player_y = FIELD_H - 2
        self.player_bullet: Bullet | None = None
        self.respawn_ticks = 0

        # Enemies
        self.spider: Spider | None = None
        self.spider_timer = SPIDER_SPAWN_INTERVAL
        self.flea: Flea | None = None
        self.flea_timer = FLEA_SPAWN_INTERVAL
        self.scorpion: Scorpion | None = None
        self.scorpion_timer = SCORPION_SPAWN_INTERVAL

        # Explosions: list of (x, y, ticks_remaining, kind)
        self.explosions: list[tuple[int, int, int, str]] = []

        # Pub/sub
        self._subs: dict[str, list[Callable[..., None]]] = {}
        self.log: list[Notification] = []

        # Initialise first wave.
        self._seed_mushroom_forest()
        self._spawn_centipede_wave(wave=1)

    # --- pub/sub --------------------------------------------------------

    def on(self, event: str, cb: Callable[..., None]) -> None:
        self._subs.setdefault(event, []).append(cb)

    def emit(self, event: str, *args: Any, **kwargs: Any) -> None:
        for cb in list(self._subs.get(event, ())):
            cb(*args, **kwargs)

    def notify(self, kind: str, text: str) -> None:
        n = Notification(kind, text)
        self.log.append(n)
        if len(self.log) > 200:
            del self.log[:50]
        self.emit("notify", n)

    # --- spawn ----------------------------------------------------------

    def _seed_mushroom_forest(self) -> None:
        """Scatter ~INITIAL_MUSHROOMS mushrooms across rows [1, PLAYER_ZONE_Y0-1].
        Avoids the top row (centipede spawn) and the player zone."""
        self.mushrooms.clear()
        placed = 0
        attempts = 0
        while placed < INITIAL_MUSHROOMS and attempts < INITIAL_MUSHROOMS * 5:
            attempts += 1
            x = self.rng.randint(0, FIELD_W - 1)
            y = self.rng.randint(1, PLAYER_ZONE_Y0 - 1)
            if (x, y) in self.mushrooms:
                continue
            self.mushrooms[(x, y)] = Mushroom(x=x, y=y)
            placed += 1

    def _spawn_centipede_wave(self, wave: int) -> None:
        """Spawn one centipede at the top of the field. Head is leftmost,
        body trails to the right. Each subsequent wave has 1 more
        segment and a shorter step period."""
        self.centipedes.clear()
        n_segs = STARTING_SEGMENTS + (wave - 1)
        period = max(2, CENTI_BASE_PERIOD - (wave - 1))
        segments: list[Segment] = []
        for i in range(n_segs):
            x = i  # lay them out on y=0 starting at left
            if x >= FIELD_W:
                x = FIELD_W - 1
            segments.append(Segment(
                x=x, y=0, dx=1, is_head=(i == 0), alive=True
            ))
        self.centipedes.append(Centipede(segments=segments, step_timer=period))

    # --- input (player) -------------------------------------------------

    def move_player(self, dx: int, dy: int) -> None:
        """Move the player by (dx, dy), clamped to the player zone."""
        if self.game_over or self.paused or self.respawn_ticks > 0:
            return
        new_x = self.player_x + dx
        new_y = self.player_y + dy
        new_x = max(0, min(FIELD_W - 1, new_x))
        new_y = max(PLAYER_ZONE_Y0, min(FIELD_H - 1, new_y))
        # Can't step into a mushroom (it blocks movement).
        if (new_x, new_y) in self.mushrooms:
            return
        self.player_x, self.player_y = new_x, new_y

    def fire(self) -> bool:
        """Spawn a player bullet if none on-screen. Classic one-bullet
        arcade rule."""
        if self.game_over or self.paused or self.respawn_ticks > 0:
            return False
        if self.player_bullet is not None:
            return False
        self.player_bullet = Bullet(x=self.player_x, y=self.player_y - 1, dy=-1)
        self.emit("fire_player")
        return True

    def toggle_pause(self) -> bool:
        if self.game_over:
            return False
        self.paused = not self.paused
        return self.paused

    # --- tick -----------------------------------------------------------

    def tick(self) -> None:
        if self.game_over or self.paused:
            return
        self.tick_count += 1

        if self.respawn_ticks > 0:
            self.respawn_ticks -= 1
            if self.respawn_ticks == 0:
                self.player_x = FIELD_W // 2
                self.player_y = FIELD_H - 2

        self._step_player_bullet()
        self._step_centipedes()
        self._step_spider()
        self._step_flea()
        self._step_scorpion()
        self._maybe_spawn_spider()
        self._maybe_spawn_flea()
        self._maybe_spawn_scorpion()
        self._step_explosions()
        self._check_wave_clear()
        self._check_game_over()

        self.emit("tick")

    # --- player bullet --------------------------------------------------

    def _step_player_bullet(self) -> None:
        b = self.player_bullet
        if b is None:
            return
        for _ in range(PLAYER_BULLET_SPEED):
            b.y -= 1
            if b.y < 0:
                self.player_bullet = None
                return
            if self._bullet_hit_at(b.x, b.y):
                self.player_bullet = None
                return

    def _bullet_hit_at(self, x: int, y: int) -> bool:
        """Return True if the bullet at (x, y) hit something (and was
        consumed). Check order: segment, enemies, mushroom."""
        # Segment.
        for centi in self.centipedes:
            for seg in centi.alive_segments():
                if seg.x == x and seg.y == y:
                    self._kill_segment(centi, seg)
                    return True
        # Spider.
        if self.spider is not None and self.spider.alive \
                and self.spider.x == x and self.spider.y == y:
            self._kill_spider()
            return True
        # Flea.
        if self.flea is not None and self.flea.alive \
                and self.flea.x == x and self.flea.y == y:
            self._damage_flea()
            return True
        # Scorpion.
        if self.scorpion is not None and self.scorpion.alive \
                and self.scorpion.x == x and self.scorpion.y == y:
            self._kill_scorpion()
            return True
        # Mushroom.
        m = self.mushrooms.get((x, y))
        if m is not None:
            self._damage_mushroom(m)
            return True
        return False

    # --- mushrooms ------------------------------------------------------

    def _damage_mushroom(self, m: Mushroom) -> None:
        m.hp -= 1
        if m.hp <= 0:
            pts = POINTS_POISON_MUSHROOM if m.poisoned else POINTS_MUSHROOM
            self.add_score(pts)
            self.mushrooms.pop((m.x, m.y), None)
            self.emit("mushroom_destroyed", m)

    def _add_mushroom_if_empty(self, x: int, y: int, poisoned: bool = False) -> None:
        if 0 <= x < FIELD_W and 0 <= y < FIELD_H:
            if (x, y) not in self.mushrooms:
                self.mushrooms[(x, y)] = Mushroom(x=x, y=y, poisoned=poisoned)

    # --- centipede ------------------------------------------------------

    def _step_centipedes(self) -> None:
        for centi in list(self.centipedes):
            if not centi.alive_segments():
                self.centipedes.remove(centi)
                continue
            centi.step_timer -= 1
            if centi.step_timer > 0:
                continue
            period = max(2, CENTI_BASE_PERIOD - (self.wave - 1))
            centi.step_timer = period
            self._advance_centipede(centi)

    def _advance_centipede(self, centi: Centipede) -> None:
        """Move each segment one step, following the head's plan. The
        iconic 'snake' movement: tail segments inherit the cell the
        segment ahead vacated."""
        segs = centi.alive_segments()
        if not segs:
            return
        head = segs[0]

        # Decide head's next cell.
        if head.plunging:
            # Plunge vertically until reaching the player zone.
            new_x, new_y = head.x, head.y + 1
            if new_y >= FIELD_H - 1:
                new_y = FIELD_H - 1
                head.plunging = False  # back to normal march at the bottom
        else:
            candidate_x = head.x + head.dx
            must_descend = False
            trigger_poison = False

            if candidate_x < 0 or candidate_x >= FIELD_W:
                must_descend = True
            else:
                m = self.mushrooms.get((candidate_x, head.y))
                if m is not None:
                    must_descend = True
                    if m.poisoned:
                        trigger_poison = True

            if must_descend:
                new_x = head.x
                new_y = head.y + 1
                # Flip direction for all segments on descent.
                new_dx = -head.dx
                if new_y >= FIELD_H:
                    # Wrap to top row — "the centipede escaped to the
                    # bottom and reappears".
                    new_y = PLAYER_ZONE_Y0 - 1
                    for s in segs:
                        s.dx = new_dx
                if trigger_poison:
                    # Start plunge on next step.
                    for s in segs:
                        s.plunging = True
            else:
                new_x = candidate_x
                new_y = head.y
                new_dx = head.dx

            # Apply direction to all segments on any wall-turn.
            for s in segs:
                s.dx = new_dx if must_descend else s.dx

        # Record the head's old cell so the segment behind can move there.
        prev_positions = [(s.x, s.y) for s in segs]
        head.x, head.y = new_x, new_y

        # Each subsequent segment takes the previous cell of its predecessor.
        for i in range(1, len(segs)):
            segs[i].x, segs[i].y = prev_positions[i - 1]

        # Check player collision after moving.
        for s in segs:
            if s.x == self.player_x and s.y == self.player_y and self.respawn_ticks == 0:
                self._kill_player()
                return

    def _kill_segment(self, centi: Centipede, seg: Segment) -> None:
        """Kill a segment and split the centipede.

        Drops a mushroom at the segment's cell and creates two smaller
        centipedes (or one, if the tail was hit)."""
        seg.alive = False
        self.explosions.append((seg.x, seg.y, 4, "segment"))
        pts = POINTS_HEAD if seg.is_head else POINTS_BODY
        self.add_score(pts)
        self.emit("segment_killed", seg, seg.is_head)

        # Drop a mushroom where the segment died.
        self._add_mushroom_if_empty(seg.x, seg.y)

        # Split at the killed segment. Use identity (not equality) because
        # two segments can share identical field values. The two halves
        # become independent chains.
        idx = next(
            (i for i, s in enumerate(centi.segments) if s is seg),
            -1,
        )
        if idx < 0:
            return
        front = [s for s in centi.segments[:idx] if s.alive]
        back = [s for s in centi.segments[idx + 1:] if s.alive]
        if not front and not back:
            return

        new_centis: list[Centipede] = []
        period = max(2, CENTI_BASE_PERIOD - (self.wave - 1))

        if front:
            # Front half keeps the head of its frontmost remaining segment.
            front[0].is_head = True
            new_centis.append(Centipede(segments=front, step_timer=period))
        if back:
            # Back half: rearmost becomes new head, direction flipped.
            back.reverse()
            back[0].is_head = True
            back_dx = -back[0].dx if back[0].dx != 0 else 1
            for s in back:
                s.dx = back_dx
            new_centis.append(Centipede(segments=back, step_timer=period))

        # Replace `centi` in the list with the new ones.
        self.centipedes.remove(centi)
        self.centipedes.extend(new_centis)

    # --- spider ---------------------------------------------------------

    def _step_spider(self) -> None:
        sp = self.spider
        if sp is None or not sp.alive:
            return
        # Collision pre-check: if the spider is already on the player
        # (e.g. spawned there), kill the player this tick regardless of
        # movement cadence.
        if sp.x == self.player_x and sp.y == self.player_y and self.respawn_ticks == 0:
            self._kill_player()
            self.spider = None
            return
        sp.step_timer -= 1
        if sp.step_timer > 0:
            return
        sp.step_timer = SPIDER_PERIOD

        # Random direction flip every so often for organic bounce.
        if self.rng.random() < 0.15:
            sp.dy = -sp.dy
        if self.rng.random() < 0.15:
            sp.dx = -sp.dx

        new_x = sp.x + sp.dx
        new_y = sp.y + sp.dy

        # Constrain to bottom half.
        if new_y < FIELD_H // 2:
            sp.dy = 1
            new_y = sp.y + 1
        if new_y >= FIELD_H:
            new_y = FIELD_H - 1
            sp.dy = -1

        if new_x < 0 or new_x >= FIELD_W:
            # Exit off the side → despawn.
            self.spider = None
            return

        sp.x, sp.y = new_x, new_y

        # Eat mushroom at landing cell occasionally.
        sp.eat_timer -= 1
        if sp.eat_timer <= 0:
            sp.eat_timer = 20
            m = self.mushrooms.pop((sp.x, sp.y), None)
            if m is not None:
                self.emit("mushroom_destroyed", m)

        # Collision with player.
        if sp.x == self.player_x and sp.y == self.player_y and self.respawn_ticks == 0:
            self._kill_player()

    def _maybe_spawn_spider(self) -> None:
        if self.spider is not None:
            return
        self.spider_timer -= 1
        if self.spider_timer > 0:
            return
        self.spider_timer = SPIDER_SPAWN_INTERVAL + self.rng.randint(-80, 120)
        side = self.rng.choice((0, FIELD_W - 1))
        dx = 1 if side == 0 else -1
        y = self.rng.randint(FIELD_H // 2, FIELD_H - 2)
        self.spider = Spider(x=side, y=y, dx=dx, dy=1)
        self.notify("spider", "spider enters the field")

    def _kill_spider(self) -> None:
        if self.spider is None:
            return
        # Distance-to-player scoring.
        dy = abs(self.spider.y - self.player_y)
        if dy <= 1:
            pts = POINTS_SPIDER_NEAR
        elif dy <= 3:
            pts = POINTS_SPIDER_MID
        else:
            pts = POINTS_SPIDER_FAR
        self.add_score(pts)
        self.explosions.append((self.spider.x, self.spider.y, 5, "spider"))
        self.emit("spider_killed", self.spider)
        self.notify("spider_hit", f"spider! +{pts}")
        self.spider = None

    # --- flea -----------------------------------------------------------

    def _step_flea(self) -> None:
        fl = self.flea
        if fl is None or not fl.alive:
            return
        fl.step_timer -= 1
        if fl.step_timer > 0:
            return
        fl.step_timer = FLEA_PERIOD
        fl.y += 1
        fl.drop_counter += 1
        # Drop a mushroom every 3 cells.
        if fl.drop_counter >= 3:
            fl.drop_counter = 0
            self._add_mushroom_if_empty(fl.x, fl.y)
        if fl.y >= FIELD_H:
            self.flea = None
            return
        # Player collision.
        if fl.x == self.player_x and fl.y == self.player_y and self.respawn_ticks == 0:
            self._kill_player()

    def _maybe_spawn_flea(self) -> None:
        if self.flea is not None:
            return
        # Only spawn if the mushroom count is low and cooldown expired.
        self.flea_timer -= 1
        if self.flea_timer > 0:
            return
        self.flea_timer = FLEA_SPAWN_INTERVAL + self.rng.randint(-60, 100)
        if len(self.mushrooms) > MIN_MUSHROOMS and self.wave < 3:
            return
        x = self.rng.randint(0, FIELD_W - 1)
        self.flea = Flea(x=x, y=0, hp=2)
        self.notify("flea", "flea incoming")

    def _damage_flea(self) -> None:
        if self.flea is None:
            return
        self.flea.hp -= 1
        if self.flea.hp <= 0:
            self.add_score(POINTS_FLEA)
            self.explosions.append((self.flea.x, self.flea.y, 4, "flea"))
            self.emit("flea_killed", self.flea)
            self.notify("flea_hit", f"flea! +{POINTS_FLEA}")
            self.flea = None
        else:
            # First hit speeds up the flea (iconic behavior).
            self.flea.step_timer = max(1, FLEA_PERIOD // 2)

    # --- scorpion -------------------------------------------------------

    def _step_scorpion(self) -> None:
        sc = self.scorpion
        if sc is None or not sc.alive:
            return
        sc.step_timer -= 1
        if sc.step_timer > 0:
            return
        sc.step_timer = SCORPION_PERIOD
        sc.x += sc.dx
        # Poison any mushroom in the cell the scorpion enters.
        m = self.mushrooms.get((sc.x, sc.y))
        if m is not None:
            m.poisoned = True
        if sc.x < 0 or sc.x >= FIELD_W:
            self.scorpion = None

    def _maybe_spawn_scorpion(self) -> None:
        if self.scorpion is not None:
            return
        if self.wave < 2:
            return
        self.scorpion_timer -= 1
        if self.scorpion_timer > 0:
            return
        self.scorpion_timer = SCORPION_SPAWN_INTERVAL + self.rng.randint(-100, 200)
        side = self.rng.choice((0, FIELD_W - 1))
        dx = 1 if side == 0 else -1
        y = self.rng.randint(4, PLAYER_ZONE_Y0 - 2)
        self.scorpion = Scorpion(x=side, y=y, dx=dx)
        self.notify("scorpion", "scorpion poisoning mushrooms")

    def _kill_scorpion(self) -> None:
        if self.scorpion is None:
            return
        self.add_score(POINTS_SCORPION)
        self.explosions.append((self.scorpion.x, self.scorpion.y, 6, "scorpion"))
        self.emit("scorpion_killed", self.scorpion)
        self.notify("scorpion_hit", f"scorpion! +{POINTS_SCORPION}")
        self.scorpion = None

    # --- player kill + respawn -----------------------------------------

    def _kill_player(self) -> None:
        self.lives -= 1
        self.explosions.append((self.player_x, self.player_y, 6, "player"))
        self.player_bullet = None
        self.emit("player_hit")
        self.notify("player_hit", f"shooter destroyed ({self.lives} left)")
        if self.lives <= 0:
            self._trigger_game_over("No lives remaining.")
        else:
            self.respawn_ticks = RESPAWN_TICKS

    # --- explosions / wave / game over ---------------------------------

    def _step_explosions(self) -> None:
        remaining = []
        for x, y, t, k in self.explosions:
            t -= 1
            if t > 0:
                remaining.append((x, y, t, k))
        self.explosions = remaining

    def _check_wave_clear(self) -> None:
        any_alive = False
        for c in self.centipedes:
            if c.alive_segments():
                any_alive = True
                break
        if not any_alive and not self.game_over:
            self._start_next_wave()

    def _start_next_wave(self) -> None:
        self.wave += 1
        self.flea = None
        self.scorpion = None
        self.spider = None
        self._spawn_centipede_wave(wave=self.wave)
        self.notify("wave", f"Wave {self.wave}")
        self.emit("wave_clear")

    # --- score / bonus --------------------------------------------------

    def add_score(self, pts: int) -> None:
        self.score += pts
        if self.score > self.high_score:
            self.high_score = self.score
        if (not self.bonus_awarded
                and self.score >= self.bonus_at
                and self.lives < 6):
            self.lives += 1
            self.bonus_awarded = True
            self.emit("bonus_life")
            self.notify("bonus", "Bonus life!")

    def _check_game_over(self) -> None:
        if self.game_over:
            return
        # Game-over is handled by lives hitting zero. No "invaders-at-
        # floor" style rule — centipede wraps instead.

    def _trigger_game_over(self, reason: str) -> None:
        self.game_over = True
        self.game_over_reason = reason
        self.notify("game_over", reason)
        self.emit("game_over", reason)

    def restart(self) -> None:
        """Reset for a new game. Keeps high_score across runs."""
        high = self.high_score
        self.__init__(seed=None)
        self.high_score = high

    # --- state snapshot ------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        total_segs = sum(len(c.alive_segments()) for c in self.centipedes)
        return {
            "tick": self.tick_count,
            "score": self.score,
            "high_score": self.high_score,
            "lives": self.lives,
            "wave": self.wave,
            "player": (self.player_x, self.player_y),
            "game_over": self.game_over,
            "paused": self.paused,
            "segments_alive": total_segs,
            "centipedes": len(self.centipedes),
            "mushrooms": len(self.mushrooms),
            "poisoned_mushrooms": sum(1 for m in self.mushrooms.values() if m.poisoned),
            "player_bullet": (self.player_bullet.x, self.player_bullet.y)
                             if self.player_bullet else None,
            "spider": None if self.spider is None else {
                "x": self.spider.x, "y": self.spider.y,
            },
            "flea": None if self.flea is None else {
                "x": self.flea.x, "y": self.flea.y, "hp": self.flea.hp,
            },
            "scorpion": None if self.scorpion is None else {
                "x": self.scorpion.x, "y": self.scorpion.y,
            },
        }
