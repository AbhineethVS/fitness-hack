"""Cadence and chase rules. All timestamps are monotonic seconds."""

from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from statistics import median

STAND_SECONDS = 2.0
MARCH_SECONDS = 8.0
MAX_MARCH_SECONDS = 16.0
MIN_CALIBRATION_STEPS = 5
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
    def __init__(self, neutral: PoseSample, threshold: float = 0.055, pace_window: float = PACE_WINDOW):
        self.neutral = neutral
        self.threshold = threshold
        self.pace_window = pace_window
        self.events: deque[float] = deque()
        self.last_step: float | None = None
        self.last_side: int | None = None
        self._candidate: int | None = None
        self._candidate_since = 0.0
        self._last_frame: float | None = None

    @staticmethod
    def contrast(sample: PoseSample, neutral: PoseSample) -> tuple[float, float, float]:
        # Compare legs, not whole-body height. Bobbing or a crouch usually moves
        # both up or down together in this coordinate system.
        knees = (sample.right_knee - sample.left_knee) - (neutral.right_knee - neutral.left_knee)
        ankles = (sample.right_ankle - sample.left_ankle) - (neutral.right_ankle - neutral.left_ankle)
        return knees, ankles, 0.6 * knees + 0.4 * ankles

    def observe(self, sample: PoseSample, now: float) -> bool:
        if self._last_frame is not None and now - self._last_frame > 0.24:
            self._candidate = None
        self._last_frame = now
        knees, ankles, signal = self.contrast(sample, self.neutral)
        # Keep a small ankle check so a single noisy knee or shifting torso
        # cannot register a step. Requiring a high lift on both joints misses
        # ordinary short steps, especially with a low camera angle.
        if signal >= self.threshold and knees >= 0.035 and ankles >= 0.025:
            side = 0
        elif signal <= -self.threshold and knees <= -0.035 and ankles <= -0.025:
            side = 1
        else:
            self._candidate = None
            return False
        if side == self.last_side:
            self._candidate = None
            return False
        if self._candidate != side:
            self._candidate = side
            self._candidate_since = now
            return False
        if now < self._candidate_since + 0.04 or (
            self.last_step is not None and now < self.last_step + 0.22
        ):
            return False
        self._candidate = None
        self.events.append(now)
        self.last_side = side
        self.last_step = now
        return True

    def pace(self, now: float) -> float:
        while self.events and now >= self.events[0] + self.pace_window:
            self.events.popleft()
        return len(self.events) * 60 / self.pace_window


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
        self._calibration_steps: list[float] = []
        self._stride_threshold = 0.055
        self._pace_window = PACE_WINDOW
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

    @property
    def calibration_steps(self) -> int:
        return len(self._calibration_steps)

    def recent_step(self, now: float) -> int | None:
        if self._strides is None or self._strides.last_step is None or not self.has_pose(now):
            return None
        return self._strides.last_side if now < self._strides.last_step + 0.4 else None

    def calibrate(self, now: float) -> None:
        if not self.has_pose(now):
            self.message = "Step back until your full body is visible, then press C."
            return
        self.phase = Phase.STAND
        self.phase_started = now
        self.message = "Stand still."
        self.meter = 100.0
        self.current_pace = self.target_pace = 0.0
        self._calibration_steps.clear()
        self._stride_threshold = 0.055
        self._pace_window = PACE_WINDOW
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
                noise = sorted(abs(Strides.contrast(pose, self.neutral)[2]) for pose in self._neutral_samples)
                noise_floor = noise[int(0.85 * (len(noise) - 1))]
                self._stride_threshold = max(0.055, min(0.10, noise_floor * 2.0 + 0.015))
                self._neutral_samples.clear()
                self._strides = Strides(self.neutral, self._stride_threshold)
                self.phase = Phase.MARCH
                self.phase_started = now
                self.message = "March in place, lifting one foot at a time."
        elif self._strides is not None and self.phase in (Phase.MARCH, Phase.LIVE):
            accepted = self._strides.observe(sample, now)
            if self.phase is Phase.MARCH:
                if accepted:
                    self._calibration_steps.append(now)
                if now >= self.phase_started + MARCH_SECONDS:
                    self._finish_march(now)

    def _finish_march(self, now: float) -> None:
        intervals = [
            after - before
            for before, after in zip(self._calibration_steps, self._calibration_steps[1:])
            if 0.21 <= after - before <= 2.4
        ]
        if len(intervals) >= MIN_CALIBRATION_STEPS - 1:
            stride_interval = median(intervals)
            self.target_pace = 0.8 * 60 / stride_interval
            self._pace_window = max(PACE_WINDOW, min(6.0, 3 * stride_interval))
            if self._strides is not None:
                self._strides.pace_window = self._pace_window
            self._start_live(now)
        elif now >= self.phase_started + MAX_MARCH_SECONDS:
            self._retry_calibration("Not enough steps. Keep both feet visible and press C to retry.")
        else:
            self.message = "Keep marching. Make sure both feet are in view."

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
            self._strides = Strides(self.neutral, self._stride_threshold, self._pace_window)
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
