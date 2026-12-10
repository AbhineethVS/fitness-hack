"""Pure full-body gesture classification (no camera or Android dependencies)."""

from collections import deque
from dataclasses import dataclass, fields
from enum import IntEnum, StrEnum
from statistics import median


class Swipe(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    DOWN = "down"
    UP = "up"


class Lane(IntEnum):
    LEFT = -1
    CENTER = 0
    RIGHT = 1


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


class CenterCalibration:
    """Capture a short, steady standing pose without any pace calibration."""

    def __init__(self, now: float):
        self.deadline = now + 12.0
        self._samples: list[Motion] = []
        self._started = now
        self._last_frame = now

    def observe(self, motion: Motion, now: float) -> Motion | None:
        if self._samples:
            origin = self._samples[0]
            unsettled = max(abs(motion.hip_x - origin.hip_x), abs(motion.hip_y - origin.hip_y))
            if unsettled > 0.22 * origin.torso or now > self._last_frame + 0.25:
                self._samples.clear()
        if not self._samples:
            self._started = now
        self._last_frame = now
        self._samples.append(motion)
        if len(self._samples) >= 5 and now >= self._started + 1.0:
            return Motion.baseline(self._samples)
        return None


class Lanes:
    """Debounce three fixed body positions around the standing calibration."""

    ENTER = 0.48
    RETURN = 0.32
    CONFIRM = 0.03

    def __init__(self, neutral: Motion):
        self.neutral = neutral
        self.reset()

    def reset(self) -> None:
        self.current = Lane.CENTER
        self._candidate: Lane | None = None
        self._since = 0.0

    @property
    def settled(self) -> bool:
        return self._candidate is self.current

    def suspend(self) -> None:
        self._candidate = None

    def centered(self, motion: Motion) -> bool:
        return (
            abs(motion.hip_x - self.neutral.hip_x) <= self.RETURN * self.neutral.torso
            and abs(motion.hip_y - self.neutral.hip_y) <= 0.20 * self.neutral.torso
        )

    def observe(self, motion: Motion, now: float) -> Lane:
        offset = (motion.hip_x - self.neutral.hip_x) / self.neutral.torso
        if offset <= -self.ENTER or (self.current is Lane.LEFT and offset < -self.RETURN):
            candidate = Lane.LEFT
        elif offset >= self.ENTER or (self.current is Lane.RIGHT and offset > self.RETURN):
            candidate = Lane.RIGHT
        else:
            candidate = Lane.CENTER
        if self._candidate != candidate:
            self._candidate, self._since = candidate, now
        elif now >= self._since + self.CONFIRM:
            self.current = candidate
        return self.current


def toward(current: Lane, target: Lane) -> Swipe | None:
    if target < current:
        return Swipe.LEFT
    if target > current:
        return Swipe.RIGHT
    return None


def after_swipe(current: Lane, swipe: Swipe) -> Lane:
    offset = int(swipe is Swipe.RIGHT) - int(swipe is Swipe.LEFT)
    return Lane(min(Lane.RIGHT, max(Lane.LEFT, current + offset)))


class Gestures:
    def __init__(self, neutral: Motion, *, jump: bool = True):
        self.neutral = neutral
        self.jump = jump
        self._history: deque[tuple[float, Motion]] = deque()
        self.reset()

    def reset(self) -> None:
        self._history.clear()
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
        if elapsed < 0.06:
            return None

        scale = self.neutral.torso
        rise_speed = (previous.hip_y - motion.hip_y) / (scale * elapsed)
        hip_drop = (motion.hip_y - self.neutral.hip_y) / scale
        left_up = (self.neutral.left_ankle_y - motion.left_ankle_y) / scale
        right_up = (self.neutral.right_ankle_y - motion.right_ankle_y) / scale
        grounded = max(abs(left_up), abs(right_up)) <= 0.15

        if grounded and abs(hip_drop) < 0.13:
            self._vertical_locked = False
        if now - self._last_action < 0.26:
            return None

        action = None
        # A clear descent can fire before the deeper threshold used for a slow squat.
        descending = motion.hip_y - previous.hip_y >= 0.08 * scale
        prior_drop = (self._history[-2][1].hip_y - self.neutral.hip_y) / scale
        early_squat = hip_drop >= 0.20 and prior_drop >= 0.12 and descending
        if not self._vertical_locked and grounded and (hip_drop >= 0.26 or early_squat):
            action = Swipe.DOWN
        elif (
            self.jump and not self._vertical_locked and hip_drop <= -0.14
            and min(left_up, right_up) >= 0.16 and rise_speed >= 1.0
        ):
            action = Swipe.UP
        if action is not None:
            self._last_action = now
            self._vertical_locked = True
        return action
