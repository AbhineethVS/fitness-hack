"""Use ADB to send swipes to one explicitly armed Android device."""

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
import os
from pathlib import Path
import re
from shutil import which
import subprocess
from time import monotonic

from .gestures import Swipe

FOREGROUND = "dumpsys window | grep -Eq 'mCurrentFocus=.*[[:space:]]com[.]kiloo[.]subwaysurf/'"
REFERENCE_SWIPE = {
    Swipe.LEFT: (760, 1200, 320, 1200),
    Swipe.RIGHT: (320, 1200, 760, 1200),
    Swipe.DOWN: (540, 1050, 540, 1550),
    Swipe.UP: (540, 1350, 540, 850),
}
MAX_SWIPE_AGE = 0.22
DEFAULT_SWIPE_MS = 90


@dataclass(frozen=True)
class SwipeTiming:
    capture_to_dispatch: float
    adb: float


def find_adb(explicit: str | None) -> str:
    if explicit:
        return explicit
    installed = which("adb")
    if installed:
        return installed
    local = os.environ.get("LOCALAPPDATA")
    if local:
        default = Path(local) / "Android" / "Sdk" / "platform-tools" / "adb.exe"
        if default.is_file():
            return str(default)
    raise RuntimeError("ADB not found. Use --adb with the Platform Tools executable path.")


def adb_command(executable: str, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [executable, *args], capture_output=True, text=True, timeout=3,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError("ADB did not respond. Check the USB connection.") from error


def select_device(listing: str, requested: str | None) -> str:
    devices = {}
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[1] in {"device", "offline", "unauthorized"}:
            devices[fields[0]] = fields[1]
    if requested is not None:
        if devices.get(requested) == "device":
            return requested
        raise RuntimeError("Selected Android device is not connected and authorized.")
    if len(devices) == 1 and next(iter(devices.values())) == "device":
        return next(iter(devices))
    if "unauthorized" in devices.values():
        raise RuntimeError("Unlock the phone and allow USB debugging.")
    if len(devices) > 1:
        raise RuntimeError("Multiple Android devices found. Select one with --serial.")
    raise RuntimeError("ADB sees no authorized Android phone. Connect it and allow USB debugging.")


def screen_size(output: str) -> tuple[int, int]:
    matches = re.findall(r"(?:Physical|Override) size:\s*(\d+)x(\d+)", output)
    if not matches:
        raise RuntimeError("ADB could not read the phone's display size.")
    width, height = map(int, matches[-1])
    if not 0 < width < height:
        raise RuntimeError("Put the phone in portrait orientation and try again.")
    return width, height


class Android:
    def __init__(self, executable: str, serial: str, size: tuple[int, int], *, swipe_ms: int = DEFAULT_SWIPE_MS):
        self.executable, self.serial, self.size = executable, serial, size
        self.swipe_ms = swipe_ms

    @classmethod
    def connect(cls, executable: str, requested: str | None, *, swipe_ms: int = DEFAULT_SWIPE_MS) -> "Android":
        listing = adb_command(executable, "devices", "-l")
        if listing.returncode:
            raise RuntimeError("ADB could not list Android devices.")
        serial = select_device(listing.stdout, requested)
        display = adb_command(executable, "-s", serial, "shell", "wm", "size")
        if display.returncode:
            raise RuntimeError("ADB could not read the phone's display size.")
        return cls(executable, serial, screen_size(display.stdout), swipe_ms=swipe_ms)

    def _checked_command(self, command: str) -> None:
        result = adb_command(
            self.executable, "-s", self.serial, "shell",
            f"if {FOREGROUND}; then {command}; else exit 42; fi",
        )
        if result.returncode == 42:
            raise RuntimeError("Subway Surfers is not in front. Bring it to the foreground.")
        if result.returncode:
            raise RuntimeError("ADB connection or input failed. Check the phone and USB cable.")

    def check_game(self) -> None:
        self._checked_command(":")

    def swipe(self, gesture: Swipe) -> None:
        width, height = self.size
        x1, y1, x2, y2 = REFERENCE_SWIPE[gesture]
        points = (round(x1 * width / 1080), round(y1 * height / 2400),
                  round(x2 * width / 1080), round(y2 * height / 2400))
        self._checked_command(f"input swipe {' '.join(map(str, points))} {self.swipe_ms}")


class PhoneLink:
    """Run one ADB operation at a time; don't queue movements or re-arm implicitly."""

    def __init__(self, android: Android, *, clock=monotonic):
        self.android = android
        self._clock = clock
        self.armed = False
        self.status = "USB ready. Start a centered run and press A after calibration."
        self.last_sent: Swipe | None = None
        self.last_timing: SwipeTiming | None = None
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._pending: Future | None = None
        self._kind: str | None = None
        self._gesture: Swipe | None = None
        self._generation = 0
        self._submitted_generation = 0
        self._last_request = float("-inf")

    def _timed_swipe(self, gesture: Swipe, captured: float) -> SwipeTiming | None:
        started = self._clock()
        if not 0 <= started - captured <= MAX_SWIPE_AGE:
            return None
        self.android.swipe(gesture)
        return SwipeTiming(started - captured, self._clock() - started)

    def _submit(self, kind: str, now: float, gesture: Swipe | None = None, captured: float = 0.0) -> None:
        self._kind, self._gesture = kind, gesture
        self._submitted_generation = self._generation
        self._last_request = now
        if gesture is None:
            self._pending = self._executor.submit(self.android.check_game)
        else:
            self._pending = self._executor.submit(self._timed_swipe, gesture, captured)

    @property
    def arming(self) -> bool:
        return self._kind == "arm"

    def toggle(self, now: float) -> None:
        if self.armed or self.arming:
            self.disarm("Disarmed. Press A with an active game run to arm.")
        elif self._pending is None:
            self.status = "Checking Subway Surfers on the selected phone..."
            self._submit("arm", now)
        else:
            self.status = "Previous USB command is finishing. Press A again."

    def disarm(self, message: str) -> None:
        self.armed = False
        self.status = message
        self._generation += 1
        self._kind = None
        if self._pending is not None:
            self._pending.cancel()

    def update(self) -> Swipe | None:
        pending = self._pending
        if pending is None or not pending.done():
            return
        kind, gesture = self._kind, self._gesture
        self._pending = self._kind = self._gesture = None
        if self._submitted_generation != self._generation:
            return
        try:
            timing = pending.result()
        except RuntimeError as error:
            self.disarm(str(error))
            return
        if kind == "arm":
            self.armed = True
            self.last_sent = None
            self.last_timing = None
            self.status = "ARMED | A disarms"
        elif kind == "swipe" and timing is not None:
            self.last_sent = gesture
            self.last_timing = timing
            return gesture
        return None

    def send(self, gesture: Swipe, captured: float, now: float) -> bool:
        if self.armed and self._pending is None and 0 <= now - captured <= MAX_SWIPE_AGE:
            self._submit("swipe", now, gesture, captured)
            return True
        return False

    def monitor(self, now: float) -> None:
        if self.armed and self._pending is None and now - self._last_request >= 1.5:
            self._submit("monitor", now)

    def close(self) -> None:
        self.disarm("Disarmed.")
        self._executor.shutdown(wait=True, cancel_futures=True)
