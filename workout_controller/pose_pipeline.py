"""Drain the camera independently of pose detection and preview drawing."""

from dataclasses import dataclass
from threading import Condition, Thread
from time import monotonic
from typing import Any


@dataclass(frozen=True)
class CameraFrame:
    sequence: int
    captured: float
    image: Any


@dataclass(frozen=True)
class PoseSample:
    frame: CameraFrame
    ready: float
    pose: Any


class PosePipeline:
    """Two latest-only slots: one raw frame and one analyzed frame."""

    def __init__(self, camera, detector, infer):
        self._camera = camera
        self._detector = detector
        self._infer = infer
        self._condition = Condition()
        self._stopped = False
        self._error = None
        self._frame = None
        self._sample = None
        self._threads = [
            Thread(target=self._capture, name="camera", daemon=True),
            Thread(target=self._analyze, name="pose", daemon=True),
        ]

    def __enter__(self):
        for thread in self._threads:
            thread.start()
        return self

    def __exit__(self, *_exc):
        with self._condition:
            self._stopped = True
            self._condition.notify_all()
        # A wedged camera driver must not hold the UI open on exit.
        for thread in self._threads:
            thread.join(timeout=1)

    def _fail(self, error: Exception) -> None:
        with self._condition:
            if not self._stopped:
                self._error = error
                self._stopped = True
                self._condition.notify_all()

    def _capture(self) -> None:
        try:
            sequence = 0
            while True:
                with self._condition:
                    if self._stopped:
                        return
                okay, image = self._camera.read()
                captured = monotonic()
                if not okay or image is None:
                    raise RuntimeError("Camera read failed. Reopen the preview to reconnect.")
                sequence += 1
                with self._condition:
                    self._frame = CameraFrame(sequence, captured, image)
                    self._condition.notify_all()
        except Exception as error:
            self._fail(error)
        finally:
            self._camera.release()

    def _analyze(self) -> None:
        sequence = 0
        try:
            with self._detector() as detector:
                while True:
                    with self._condition:
                        self._condition.wait_for(
                            lambda: self._stopped or self._frame is not None
                            and self._frame.sequence > sequence
                        )
                        if self._stopped:
                            return
                        frame = self._frame
                    sequence = frame.sequence
                    pose = self._infer(detector, frame)
                    with self._condition:
                        self._sample = PoseSample(frame, monotonic(), pose)
                        self._condition.notify_all()
        except Exception as error:
            self._fail(error)

    def latest(self, after: int, *, timeout: float = 0.0) -> PoseSample | None:
        """Return the newest result, never a queue of older analyses."""
        with self._condition:
            def available():
                return self._sample is not None and self._sample.frame.sequence > after

            if timeout > 0:
                self._condition.wait_for(lambda: self._stopped or available(), timeout)
            if self._error is not None:
                raise RuntimeError(str(self._error)) from self._error
            return self._sample if not self._stopped and available() else None
