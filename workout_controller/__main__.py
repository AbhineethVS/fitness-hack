"""Phase 2 local webcam preview; does not connect to Android."""

import argparse
from math import hypot
import os
from pathlib import Path
from threading import Event, Lock
from time import monotonic

import cv2
import mediapipe as mp

from .cadence import Chase, MARCH_SECONDS, Phase, PoseSample, STAND_SECONDS
from .model import DEFAULT_MODEL, download_model

WINDOW = "Chase Meter - Camera only"


def pose_sample(result, aspect: float) -> PoseSample | None:
    if not result.pose_landmarks:
        return None
    points = result.pose_landmarks[0]
    required = (0, 11, 12, 23, 24, 25, 26, 27, 28)
    if len(points) <= max(required):
        return None
    if any(
        (points[i].visibility or 0.0) < 0.55
        or not 0 <= points[i].x <= 1 or not 0 <= points[i].y <= 1
        for i in required
    ):
        return None
    hip_x = (points[23].x + points[24].x) / 2
    hip_y = (points[23].y + points[24].y) / 2
    shoulder_x = (points[11].x + points[12].x) / 2
    shoulder_y = (points[11].y + points[12].y) / 2
    torso = hypot((hip_x - shoulder_x) * aspect, hip_y - shoulder_y)
    if torso < 0.04 or hip_y <= shoulder_y:
        return None
    return PoseSample(*((points[i].y - hip_y) / torso for i in (25, 26, 27, 28)))


def mp_image(frame):
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))


def open_camera(index: int):
    # DirectShow avoids slow Media Foundation negotiation on some Windows webcams.
    backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
    camera = cv2.VideoCapture(index, backend)
    if not camera.isOpened() and backend != cv2.CAP_ANY:
        camera.release()
        camera = cv2.VideoCapture(index)
    if not camera.isOpened():
        camera.release()
        raise RuntimeError(f"Could not open camera {index}. Check camera access or try --camera 1.")
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    return camera


def live_detector(base_options, callback):
    return mp.tasks.vision.PoseLandmarker.create_from_options(
        mp.tasks.vision.PoseLandmarkerOptions(
            base_options=base_options,
            running_mode=mp.tasks.vision.RunningMode.LIVE_STREAM,
            num_poses=1,
            result_callback=callback,
        )
    )


def check_camera(camera, base_options) -> None:
    okay, frame = camera.read()
    if not okay:
        raise RuntimeError("The camera opened but did not return a frame.")
    received = Event()

    def on_pose(result, output_image, _timestamp_ms):
        pose_sample(result, output_image.width / output_image.height)
        received.set()

    with live_detector(base_options, on_pose) as detector:
        detector.detect_async(mp_image(frame), int(monotonic() * 1000))
        if not received.wait(timeout=5):
            raise RuntimeError("The live pose detector did not return a result.")
    hud(frame, Chase(), monotonic())
    print(f"Camera and pose model are working ({frame.shape[1]}x{frame.shape[0]}).")


def hud(frame, chase: Chase, now: float):
    preview = cv2.flip(frame, 1)
    if preview.shape[1] < 800:
        scale = 800 / preview.shape[1]
        preview = cv2.resize(preview, None, fx=scale, fy=scale)
    canvas = cv2.copyMakeBorder(preview, 136, 31, 0, 0, cv2.BORDER_CONSTANT, value=(24, 24, 24))
    height, width = canvas.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    bar_color = (100, 220, 90) if chase.meter > 40 else (45, 80, 245)
    cv2.putText(canvas, f"CHASE {chase.meter:.0f}% | {chase.phase.upper()}", (16, 29),
                font, 0.72, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.rectangle(canvas, (16, 42), (width - 16, 57), (65, 65, 65), -1)
    if chase.meter > 0:
        cv2.rectangle(canvas, (16, 42), (16 + int((width - 32) * chase.meter / 100), 57),
                      bar_color, -1)
    pose_ok = chase.has_pose(now)
    if not pose_ok:
        pace = "Pace unavailable"
    else:
        pace = f"{chase.current_pace:.0f} steps/min  |  target {chase.target_pace:.0f}"
    framing = "Full body visible" if pose_ok else "Show head, hips, knees, and feet"
    cv2.putText(canvas, f"{pace}  |  {framing}", (16, 85), font, 0.54,
                (210, 210, 210), 1, cv2.LINE_AA)
    message = chase.message
    if chase.phase in (Phase.STAND, Phase.MARCH):
        length = STAND_SECONDS if chase.phase is Phase.STAND else MARCH_SECONDS
        duration_left = max(0, length - (now - chase.phase_started))
        message = f"{message} {duration_left:.0f}s"
        if chase.phase is Phase.MARCH:
            message += f"  ({chase.calibration_steps} steps)"
    cv2.putText(canvas, message, (16, 114), font, 0.61, (245, 245, 245), 1, cv2.LINE_AA)
    cv2.putText(canvas, "C calibrate  |  SPACE pause/resume  |  Q quit  |  No Android input",
                (16, height - 10), font, 0.53, (210, 210, 210), 1, cv2.LINE_AA)
    return canvas


def run_preview(camera, base_options) -> None:
    chase = Chase()
    latest = None
    lock = Lock()

    def on_pose(result, output_image, timestamp_ms):
        nonlocal latest
        sample = pose_sample(result, output_image.width / output_image.height)
        with lock:
            latest = (sample, timestamp_ms / 1000)

    try:
        with live_detector(base_options, on_pose) as detector:
            last_submitted = -1
            while True:
                okay, frame = camera.read()
                if not okay:
                    raise RuntimeError("Camera read failed. Reopen the preview to reconnect.")
                timestamp_ms = int(monotonic() * 1000)
                if timestamp_ms > last_submitted:
                    detector.detect_async(mp_image(frame), timestamp_ms)
                    last_submitted = timestamp_ms
                with lock:
                    result, latest = latest, None
                if result is not None:
                    chase.frame(*result)
                now = monotonic()
                chase.advance(now)
                cv2.imshow(WINDOW, hud(frame, chase, now))
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q"), ord("Q")) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if key in (ord("c"), ord("C")):
                    chase.calibrate(monotonic())
                elif key == ord(" "):
                    chase.toggle(monotonic())
    finally:
        cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0, help="Camera index (default: 0)")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="Path to the pose .task file")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download-model", action="store_true", help="Download the official Lite model and exit")
    mode.add_argument("--check-camera", action="store_true", help="Test one camera frame and the model without opening the HUD")
    args = parser.parse_args()
    try:
        if args.download_model:
            download_model(args.model)
            print(f"Pose model ready: {args.model}")
            return
        if not args.model.is_file():
            parser.exit(1, "Pose model missing. Run again with --download-model first.\n")
        base_options = mp.tasks.BaseOptions(model_asset_path=str(args.model))
        camera = open_camera(args.camera)
        try:
            if args.check_camera:
                check_camera(camera, base_options)
            else:
                run_preview(camera, base_options)
        finally:
            camera.release()
    except (OSError, RuntimeError, ValueError, cv2.error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
