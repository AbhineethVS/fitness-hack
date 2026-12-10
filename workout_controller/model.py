"""Resolve the local MediaPipe model and fetch it on explicit request."""

import os
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)
CACHE_HOME = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache")
DEFAULT_MODEL = CACHE_HOME / "fitness-hack" / "pose_landmarker_lite.task"


def download_model(destination: Path) -> None:
    if destination.is_file():
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = None
    try:
        with urlopen(MODEL_URL, timeout=30) as source:
            with NamedTemporaryFile(dir=destination.parent, delete=False) as target:
                partial = Path(target.name)
                copyfileobj(source, target)
        partial.replace(destination)
    finally:
        if partial is not None:
            partial.unlink(missing_ok=True)
