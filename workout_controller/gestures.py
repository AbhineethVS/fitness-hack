"""Pure full-body gesture classification (no camera or Android dependencies)."""

from collections import deque
from dataclasses import dataclass, fields
from enum import StrEnum
from statistics import median


class Swipe(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    DOWN = "down"
    UP = "up"


@dataclass(frozen=True)
class Motion:
    """Image-plane coordinates in frame-height units; positive x is player-right."""

    hip_x: float
    hip_y: float
    left_ankle_y: float
    right_ankle_y: float
    torso: float

    @classmethod
    def baseline(cls, samples: list["Motion"]) -> "Motion":
        return cls(*(median(getattr(sample, field.name) for sample in samples) for field in fields(cls)))


class Gestures:
    def __init__(self, neutral: Motion, *, jump: bool = True):
        self.neutral = neutral
        self.jump = jump
        self._history: deque[tuple[float, Motion]] = deque()
        self.reset()

    def reset(self) -> None:
        self._history.clear()
        self._anchor_x: float | None = None
        self._still_since: float | None = None
        self._side_locked = False
        self._vertical_locked = False
        self._last_action = float("-inf")

    def observe(self, motion: Motion, now: float) -> Swipe | None:
        if self._history and now <= self._history[-1][0]:
            return None
        if self._history and now - self._history[-1][0] > 0.25:
            self.reset()
        self._history.append((now, motion))
        while len(self._history) > 1 and self._history[1][0] <= now - 0.12:
            self._history.popleft()
        previous_time, previous = self._history[0]
        elapsed = now - previous_time
        if self._anchor_x is None:
            self._anchor_x = motion.hip_x
        if elapsed < 0.06:
            return None

        scale = self.neutral.torso
        lateral_speed = (motion.hip_x - previous.hip_x) / (scale * elapsed)
        rise_speed = (previous.hip_y - motion.hip_y) / (scale * elapsed)
        hip_drop = (motion.hip_y - self.neutral.hip_y) / scale
        left_up = (self.neutral.left_ankle_y - motion.left_ankle_y) / scale
        right_up = (self.neutral.right_ankle_y - motion.right_ankle_y) / scale
        grounded = max(abs(left_up), abs(right_up)) <= 0.15

        # A lateral movement fires once, then its destination becomes the new
        # starting point after settling. Holding the lean cannot repeat it.
        if abs(lateral_speed) < 0.32:
            if self._still_since is None:
                self._still_since = now
            elif now - self._still_since >= 0.18:
                self._side_locked = False
                self._anchor_x = motion.hip_x
        else:
            self._still_since = None

        if grounded and abs(hip_drop) < 0.13:
            self._vertical_locked = False
        if now - self._last_action < 0.26:
            return None

        action = None
        if not self._vertical_locked and grounded and hip_drop >= 0.26 and rise_speed <= -0.75:
            action = Swipe.DOWN
        elif (
            self.jump and not self._vertical_locked and hip_drop <= -0.14
            and min(left_up, right_up) >= 0.16 and rise_speed >= 1.0
        ):
            action = Swipe.UP
        elif not self._side_locked:
            offset = (motion.hip_x - self._anchor_x) / scale
            if offset <= -0.38 and lateral_speed <= -0.65:
                action = Swipe.LEFT
            elif offset >= 0.38 and lateral_speed >= 0.65:
                action = Swipe.RIGHT

        if action is not None:
            self._last_action = now
            if action in (Swipe.UP, Swipe.DOWN):
                self._vertical_locked = True
            else:
                self._side_locked = True
        return action
