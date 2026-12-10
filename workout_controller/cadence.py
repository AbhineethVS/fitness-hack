"""Cadence and chase rules. All timestamps are monotonic seconds."""

from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from statistics import median

STAND_SECONDS = 2.0
MARCH_SECONDS = 8.0
PACE_WINDOW = 2.5
STALE_AFTER = 0.35
PAUSE_AFTER = 1.2
GRACE_SECONDS = 1.5


@dataclass(frozen=True)
class PoseSample:
    """Vertical distance from hip center to each knee/ankle, in torso lengths."""

    left_knee: float
    right_knee: float
    left_ankle: float
    right_ankle: float


class Phase(StrEnum):
    READY = "ready"
    STAND = "stand"
    MARCH = "march"
    LIVE = "live"
    PAUSED = "paused"
    CAUGHT = "caught"


class FramingGate:
    """Wait for a solo player to step away from the laptop after pressing a key."""

    def __init__(self) -> None:
        self.started: float | None = None
        self.visible_since: float | None = None

    def start(self, now: float) -> None:
        self.started = now
        self.visible_since = None

    def poll(self, now: float, visible: bool) -> str:
        if self.started is None:
            return "idle"
        if now >= self.started + 12:
            self.started = None
            return "expired"
        if not visible:
            self.visible_since = None
        elif self.visible_since is None:
            self.visible_since = now
        elif now >= self.visible_since + 0.55:
            self.started = None
            return "ready"
        return "waiting"


class Strides:
    def __init__(self, neutral: PoseSample):
        self.neutral = neutral
        self.events: deque[float] = deque()
        self.raised = [False, False]
        self.last_side: int | None = None

    def observe(self, sample: PoseSample, now: float) -> bool:
        knees = (
            self.neutral.left_knee - sample.left_knee,
            self.neutral.right_knee - sample.right_knee,
        )
        ankles = (
            self.neutral.left_ankle - sample.left_ankle,
            self.neutral.right_ankle - sample.right_ankle,
        )
        high = [knee >= 0.20 and ankle >= 0.08 for knee, ankle in zip(knees, ankles)]
        candidates = [i for i in (0, 1) if high[i] and not self.raised[i]]
        for i in (0, 1):
            if high[i]:
                self.raised[i] = True
            elif knees[i] <= 0.09 and ankles[i] <= 0.04:
                self.raised[i] = False

        # A two-leg rise (e.g. a jump) is not a stride. Require cadence to alternate.
        if sum(high) != 1 or len(candidates) != 1:
            return False
        side = candidates[0]
        if side == self.last_side or (self.events and now - self.events[-1] < 0.22):
            return False
        self.events.append(now)
        self.last_side = side
        return True

    def pace(self, now: float) -> float:
        while self.events and self.events[0] <= now - PACE_WINDOW:
            self.events.popleft()
        return len(self.events) * 60 / PACE_WINDOW


class Chase:
    def __init__(self):
        self.phase = Phase.READY
        self.message = "Press C to calibrate."
        self.meter = 100.0
        self.target_pace = 0.0
        self.current_pace = 0.0
        self.neutral: PoseSample | None = None
        self._neutral_samples: list[PoseSample] = []
        self._strides: Strides | None = None
        self.calibration_steps = 0
        self.phase_started = 0.0
        self._last_frame: float | None = None
        self._last_valid: float | None = None
        self._visible = False
        self._last_tick: float | None = None
        self._below_since: float | None = None

    def has_pose(self, now: float) -> bool:
        return (
            self._visible and self._last_valid is not None
            and now - self._last_valid <= STALE_AFTER
        )

    def calibrate(self, now: float) -> None:
        if not self.has_pose(now):
            self.message = "Step back until your full body is visible, then press C."
            return
        self.phase = Phase.STAND
        self.phase_started = now
        self.message = "Stand still."
        self.meter = 100.0
        self.current_pace = self.target_pace = 0.0
        self.calibration_steps = 0
        self.neutral = None
        self._neutral_samples.clear()
        self._strides = None

    def frame(self, sample: PoseSample | None, now: float) -> None:
        if self._last_frame is not None and now <= self._last_frame:
            return
        self._last_frame = now
        self._check_tracking_loss(now)
        self._visible = sample is not None
        if sample is None:
            return
        self._last_valid = now

        if self.phase is Phase.STAND:
            self._neutral_samples.append(sample)
            if now >= self.phase_started + STAND_SECONDS:
                if len(self._neutral_samples) < 8:
                    self._retry_calibration("Too few camera frames. Press C to retry.")
                    return
                self.neutral = PoseSample(*(
                    median(getattr(pose, field) for pose in self._neutral_samples)
                    for field in ("left_knee", "right_knee", "left_ankle", "right_ankle")
                ))
                self._neutral_samples.clear()
                self._strides = Strides(self.neutral)
                self.phase = Phase.MARCH
                self.phase_started = now
                self.message = "March at a comfortable pace."
        elif self._strides is not None and self.phase in (Phase.MARCH, Phase.LIVE):
            accepted = self._strides.observe(sample, now)
            if self.phase is Phase.MARCH:
                self.calibration_steps += int(accepted)
                if now >= self.phase_started + MARCH_SECONDS:
                    if self.calibration_steps < 6:
                        self._retry_calibration("Too few alternating steps. Press C to retry.")
                        return
                    elapsed = now - self.phase_started
                    self.target_pace = 0.8 * 60 * self.calibration_steps / elapsed
                    self._start_live(now)

    def _retry_calibration(self, message: str) -> None:
        self.phase = Phase.READY
        self.message = message
        self._neutral_samples.clear()
        self._strides = None

    def pause(self, message: str) -> None:
        self.phase = Phase.PAUSED
        self.message = message
        self.current_pace = 0.0
        self._below_since = None
        self._strides = None

    def _check_tracking_loss(self, now: float) -> None:
        last_seen = max(self.phase_started, self._last_valid or 0.0)
        if now - last_seen < PAUSE_AFTER:
            return
        if self.phase is Phase.LIVE:
            self.pause("Tracking lost. Step into frame and resume when ready.")
        elif self.phase in (Phase.STAND, Phase.MARCH):
            self._retry_calibration("Tracking lost during calibration. Press C to retry.")

    def _start_live(self, now: float) -> None:
        self.phase = Phase.LIVE
        self.phase_started = now
        self._last_tick = now
        self._below_since = None
        self.message = "Keep marching to stay ahead."

    def toggle(self, now: float) -> None:
        if self.phase is Phase.LIVE:
            self.pause("Paused. Press SPACE to resume.")
        elif self.phase in (Phase.PAUSED, Phase.CAUGHT) and self.neutral is not None:
            if not self.has_pose(now):
                self.message = "Step back into frame before resuming."
                return
            if self.phase is Phase.CAUGHT:
                self.meter = 100.0
            self._strides = Strides(self.neutral)
            self._start_live(now)

    def advance(self, now: float) -> None:
        dt = 0.0 if self._last_tick is None else min(0.25, max(0.0, now - self._last_tick))
        self._last_tick = now
        self._check_tracking_loss(now)
        if not self.has_pose(now):
            self.current_pace = 0.0
            self._below_since = None
            return
        self.current_pace = self._strides.pace(now) if self._strides else 0.0
        if self.phase is not Phase.LIVE:
            return
        if self.current_pace >= self.target_pace:
            self._below_since = None
            self.meter = min(100.0, self.meter + 25 * dt)
            self.message = "On pace. Stay ahead!"
        else:
            if self._below_since is None:
                self._below_since = now
            if now - self._below_since >= GRACE_SECONDS:
                drain_time = min(dt, now - self._below_since - GRACE_SECONDS)
                self.meter = max(0.0, self.meter - 20 * drain_time)
                self.message = "Guard closing in. Pick up your pace!"
            else:
                self.message = "Below pace. Keep moving."

        if self.meter == 0:
            self.phase = Phase.CAUGHT
            self.message = "Caught! Press SPACE to try again."
            self._strides = None
