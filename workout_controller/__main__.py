"""Preview the workout locally, or control Subway Surfers on an Android phone."""

import argparse
from dataclasses import dataclass
from math import hypot
import os
from pathlib import Path
from threading import Event, Lock
from time import monotonic

import cv2
import mediapipe as mp

from .android import Android, PhoneLink, find_adb
from .cadence import Chase, FramingGate, MIN_CALIBRATION_STEPS, Phase, PoseSample, STALE_AFTER, STAND_SECONDS
from .gestures import Gestures, Motion, Swipe
from .model import DEFAULT_MODEL, download_model
from .skeleton import Point, draw_skeleton

WINDOW = "Chase Meter"
DEFAULT_RESOLUTION = (1280, 720)


@dataclass(frozen=True)
class PoseFrame:
    points: tuple[Point, ...] = ()
    cadence: PoseSample | None = None
    motion: Motion | None = None


def pose_frame(result, aspect: float) -> PoseFrame:
    if not result.pose_landmarks:
        return PoseFrame()
    landmarks = result.pose_landmarks[0]
    points = tuple(
        (p.x, p.y) if (p.visibility or 0.0) >= 0.55 and 0 <= p.x <= 1 and 0 <= p.y <= 1
        else None
        for p in landmarks
    )
    required = (0, 11, 12, 23, 24, 25, 26, 27, 28)
    if len(points) <= max(required) or any(points[i] is None for i in required):
        return PoseFrame(points)
    hip_x = (landmarks[23].x + landmarks[24].x) / 2
    hip_y = (landmarks[23].y + landmarks[24].y) / 2
    shoulder_x = (landmarks[11].x + landmarks[12].x) / 2
    shoulder_y = (landmarks[11].y + landmarks[12].y) / 2
    torso = hypot((hip_x - shoulder_x) * aspect, hip_y - shoulder_y)
    if torso < 0.04 or hip_y <= shoulder_y:
        return PoseFrame(points)
    cadence = PoseSample(*((landmarks[i].y - hip_y) / torso for i in (25, 26, 27, 28)))
    motion = Motion((0.5 - hip_x) * aspect, hip_y, landmarks[27].y, landmarks[28].y, torso)
    return PoseFrame(points, cadence, motion)


def mp_image(frame):
    height, width = frame.shape[:2]
    scale = min(1.0, 960 / max(width, height))
    if scale < 1:
        frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))


def resolution(value: str) -> tuple[int, int]:
    try:
        width, height = (int(value) for value in value.lower().split("x"))
        if width < 320 or height < 240:
            raise ValueError
    except ValueError as error:
        raise argparse.ArgumentTypeError("Enter a camera size like 1280x720 or 640x480.") from error
    return width, height


def open_camera(index: int, requested: tuple[int, int]):
    backends = (cv2.CAP_DSHOW, cv2.CAP_MSMF) if os.name == "nt" else (cv2.CAP_ANY,)
    modes = (requested,) if requested == (640, 480) else (requested, (640, 480))
    for backend in backends:
        for width, height in modes:
            camera = cv2.VideoCapture(index, backend)
            if not camera.isOpened():
                camera.release()
                break
            if backend == cv2.CAP_DSHOW and width >= 1280:
                camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            camera.set(cv2.CAP_PROP_FPS, 30)
            okay, frame = camera.read()
            if okay and frame is not None:
                return camera
            camera.release()
    raise RuntimeError(
        f"Could not read camera {index}. Close other camera apps or try --camera 1."
    )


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
        pose_frame(result, output_image.width / output_image.height)
        received.set()

    with live_detector(base_options, on_pose) as detector:
        detector.detect_async(mp_image(frame), int(monotonic() * 1000))
        if not received.wait(timeout=5):
            raise RuntimeError("The live pose detector did not return a result.")
    hud(frame, Chase(), monotonic())
    print(f"Camera and pose model are working ({frame.shape[1]}x{frame.shape[0]}).")


def hud(frame, chase: Chase, now: float, points: tuple[Point, ...] = (),
        phone: PhoneLink | None = None, detected: Swipe | None = None):
    camera_height, camera_width = frame.shape[:2]
    scale = min(max(1, 960 / camera_width), 1024 / camera_width, 540 / camera_height)
    preview = cv2.flip(frame, 1)
    if scale != 1:
        interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        preview = cv2.resize(preview, None, fx=scale, fy=scale, interpolation=interpolation)
    draw_skeleton(preview, points)
    padding = max(0, 800 - preview.shape[1])
    canvas = cv2.copyMakeBorder(
        preview, 151, 50, padding // 2, padding - padding // 2,
        cv2.BORDER_CONSTANT, value=(24, 24, 24),
    )
    height, width = canvas.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    bar_color = (100, 220, 90) if chase.meter > 40 else (45, 80, 245)
    phase = {
        Phase.STAND: "CALIBRATION 1/2: STAND",
        Phase.MARCH: "CALIBRATION 2/2: MARCH",
    }.get(chase.phase, chase.phase.upper())
    cv2.putText(canvas, f"CHASE {chase.meter:.0f}%  |  {phase}", (16, 29),
                font, 0.70, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.rectangle(canvas, (16, 42), (width - 16, 57), (65, 65, 65), -1)
    if chase.meter > 0:
        cv2.rectangle(canvas, (16, 42), (16 + int((width - 32) * chase.meter / 100), 57),
                      bar_color, -1)
    pose_ok = chase.has_pose(now)
    if not pose_ok:
        pace = "Pace unavailable"
    else:
        pace = f"{chase.current_pace:.0f} steps/min  |  target {chase.target_pace:.0f}"
    framing = "Tracking: full body" if pose_ok else "Tracking: show your head and both feet"
    cv2.putText(canvas, f"{framing}  |  Camera {camera_width}x{camera_height}", (16, 85), font, 0.54,
                (210, 210, 210), 1, cv2.LINE_AA)
    message = chase.message
    if chase.phase is Phase.STAND:
        duration_left = max(0, STAND_SECONDS - (now - chase.phase_started))
        message = f"{message} {duration_left:.0f}s"
    cv2.putText(canvas, message, (16, 113), font, 0.61, (245, 245, 245), 1, cv2.LINE_AA)
    step = chase.recent_step(now)
    step_text = ("Left step", "Right step")[step] if step is not None else "Waiting for a step"
    if chase.phase is Phase.MARCH:
        detail = f"{step_text}  |  Steps seen: {chase.calibration_steps} (need {MIN_CALIBRATION_STEPS})"
    elif chase.phase is Phase.LIVE and step is not None:
        detail = f"{pace}  |  {step_text}"
    else:
        detail = pace
    cv2.putText(canvas, detail, (16, 137), font, 0.55,
                (150, 248, 177) if step is not None else (210, 210, 210), 1, cv2.LINE_AA)
    if phone is None:
        status = "DRY RUN | No phone input"
        if detected is not None:
            status += f" | Detected: {detected.upper()}"
        controls = "C calibrate  |  SPACE pause/resume  |  Q quit"
    else:
        status = phone.status
        if phone.last_sent is not None:
            status += f" | Sent: {phone.last_sent.upper()}"
        controls = "C calibrate  |  A arm/disarm  |  SPACE pause  |  Q quit"
    cv2.putText(canvas, status, (16, height - 29), font, 0.55,
                (150, 248, 177) if phone and phone.armed else (180, 214, 249), 1, cv2.LINE_AA)
    cv2.putText(canvas, controls, (16, height - 9), font, 0.53,
                (210, 210, 210), 1, cv2.LINE_AA)
    return canvas


def run_preview(camera, base_options, phone: PhoneLink | None, *, jump: bool) -> None:
    chase = Chase()
    gate = FramingGate()
    pending: str | None = None
    gestures: Gestures | None = None
    neutral: list[Motion] = []
    points: tuple[Point, ...] = ()
    last_pose = float("-inf")
    detected: Swipe | None = None
    latest = None
    lock = Lock()

    def on_pose(result, output_image, timestamp_ms):
        nonlocal latest
        pose = pose_frame(result, output_image.width / output_image.height)
        with lock:
            latest = (pose, timestamp_ms / 1000)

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
                now = monotonic()
                if phone is not None:
                    was_armed = phone.armed
                    phone.update()
                    if phone.armed and not was_armed:
                        if not chase.has_pose(now) or gestures is None:
                            phone.disarm("Full-body tracking is needed to arm.")
                        else:
                            gestures.reset()
                            if chase.phase in (Phase.PAUSED, Phase.CAUGHT):
                                chase.toggle(now)
                    elif was_armed and not phone.armed and chase.phase is Phase.LIVE:
                        chase.pause("Phone input lost. Bring the game back and press A.")

                action = None
                if result is not None and 0 <= now - result[1] <= STALE_AFTER:
                    pose, last_pose = result
                    points = pose.points
                    previous = chase.phase
                    if previous is Phase.STAND and pose.motion is not None:
                        neutral.append(pose.motion)
                    chase.frame(pose.cadence, last_pose)
                    if previous is Phase.STAND and chase.phase is Phase.MARCH and neutral:
                        gestures = Gestures(Motion.baseline(neutral), jump=jump)
                        neutral.clear()
                    if previous is Phase.MARCH and chase.phase is Phase.LIVE and phone is not None:
                        chase.pause("Calibration done. Start a game run, then press A.")
                    if gestures is not None and pose.motion is not None and chase.phase is Phase.LIVE:
                        if phone is None or phone.armed:
                            action = gestures.observe(pose.motion, last_pose)
                chase.advance(now)
                if pending is not None:
                    framing = gate.poll(now, chase.has_pose(now))
                    if framing == "ready":
                        if pending == "calibrate":
                            chase.calibrate(now)
                        elif phone is not None:
                            phone.toggle(now)
                            chase.message = "Confirm the game run is active."
                        pending = None
                    elif framing == "expired":
                        key_name = "C" if pending == "calibrate" else "A"
                        chase.message = f"Full body not detected. Press {key_name} to try again."
                        pending = None
                    else:
                        chase.message = "Step back into frame."
                if not chase.has_pose(now) and gestures is not None:
                    gestures.reset()
                if phone is not None:
                    if phone.armed and chase.phase is not Phase.LIVE:
                        phone.disarm("Disarmed. Press A with an active game run.")
                        if chase.phase is Phase.CAUGHT:
                            chase.message = "Caught! Start a new phone run and press A."
                    if action is not None and chase.phase is Phase.LIVE and chase.has_pose(now):
                        phone.send(action, last_pose, now)
                    phone.monitor(now)
                elif action is not None and chase.phase is Phase.LIVE:
                    detected = action
                cv2.imshow(WINDOW, hud(frame, chase, now,
                                       points if now - last_pose <= STALE_AFTER else (),
                                       phone, detected))
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q"), ord("Q")) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if key in (ord("c"), ord("C")):
                    chase = Chase()
                    gestures = detected = None
                    neutral.clear()
                    if phone is not None:
                        phone.disarm("Disarmed during calibration.")
                    pending = "calibrate"
                    gate.start(now)
                elif key == ord(" "):
                    pending = None
                    if phone is None:
                        chase.toggle(now)
                        if chase.phase is Phase.READY:
                            chase.message = "Press C to calibrate."
                        if gestures is not None:
                            gestures.reset()
                    else:
                        phone.disarm("Paused. Press A with an active game run.")
                        if chase.phase is Phase.LIVE:
                            chase.pause("Paused. Press A to resume.")
                elif key in (ord("a"), ord("A")) and phone is not None:
                    if pending == "arm" or phone.armed or phone.arming:
                        pending = None
                        phone.disarm("Disarmed. Press A with an active game run to arm.")
                        if chase.phase is Phase.LIVE:
                            chase.pause("Disarmed. Press A to resume.")
                        else:
                            chase.message = "Disarmed. Press A to resume."
                    elif gestures is not None and chase.phase in (Phase.PAUSED, Phase.CAUGHT):
                        pending = "arm"
                        gate.start(now)
                    else:
                        phone.status = "Finish calibration before arming."
    finally:
        cv2.destroyAllWindows()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0, help="Camera index (default: 0)")
    parser.add_argument("--resolution", type=resolution, default=DEFAULT_RESOLUTION,
                        help="Requested webcam size (default: 1280x720)")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL, help="Path to the pose .task file")
    parser.add_argument("--adb", help="Path to the ADB executable (normally detected automatically)")
    parser.add_argument("--serial", help="Device serial if more than one device is connected")
    parser.add_argument("--no-jump", action="store_true", help="Disable the jump gesture")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download-model", action="store_true", help="Download the official Lite model and exit")
    mode.add_argument("--check-camera", action="store_true", help="Test one camera frame and the model without opening the HUD")
    mode.add_argument("--phone", action="store_true", help="Enable explicitly armed swipes to Subway Surfers over USB")
    mode.add_argument("--check-phone", action="store_true", help="Check ADB and foreground game without sending input")
    args = parser.parse_args()
    phone = None
    try:
        if args.download_model:
            download_model(args.model)
            print(f"Pose model ready: {args.model}")
            return
        if args.phone or args.check_phone:
            android = Android.connect(find_adb(args.adb), args.serial)
            if args.check_phone:
                android.check_game()
                print(f"Subway Surfers is in front on the {android.size[0]}x{android.size[1]} phone. No swipe sent.")
                return
            phone = PhoneLink(android)
        if not args.model.is_file():
            parser.exit(1, "Pose model missing. Run again with --download-model first.\n")
        base_options = mp.tasks.BaseOptions(model_asset_path=str(args.model))
        camera = open_camera(args.camera, args.resolution)
        try:
            if args.check_camera:
                check_camera(camera, base_options)
            else:
                run_preview(camera, base_options, phone, jump=not args.no_jump)
        finally:
            camera.release()
    except (OSError, RuntimeError, ValueError, cv2.error) as error:
        parser.exit(1, f"{error}\n")
    finally:
        if phone is not None:
            phone.close()


if __name__ == "__main__":
    main()
