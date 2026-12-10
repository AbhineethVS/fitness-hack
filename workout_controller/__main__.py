"""Preview body controls locally, or play Subway Surfers on an Android phone."""

import argparse
from dataclasses import dataclass
from math import hypot
import os
from pathlib import Path
from threading import Event, Lock
from time import monotonic

import cv2
import mediapipe as mp

from .android import Android, MAX_SWIPE_AGE, PhoneLink, find_adb
from .cadence import FramingGate, STALE_AFTER
from .gestures import CenterCalibration, Gestures, Lane, Lanes, Motion, Swipe, after_swipe, toward
from .model import DEFAULT_MODEL, download_model
from .skeleton import Point, draw_skeleton

WINDOW = "Subway Surfers - Body Controller"
DEFAULT_RESOLUTION = (1280, 720)


@dataclass(frozen=True)
class PoseFrame:
    points: tuple[Point, ...] = ()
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
    motion = Motion((0.5 - hip_x) * aspect, hip_y, landmarks[27].y, landmarks[28].y, torso)
    return PoseFrame(points, motion)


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
    hud(frame)
    print(f"Camera and pose model are working ({frame.shape[1]}x{frame.shape[0]}).")


def hud(frame, pose: PoseFrame = PoseFrame(), lanes: Lanes | None = None, *,
        message: str = "Press C, then stand still in the center.",
        phone: PhoneLink | None = None, detected: Swipe | None = None):
    camera_height, camera_width = frame.shape[:2]
    scale = min(max(1, 960 / camera_width), 1024 / camera_width, 540 / camera_height)
    preview = cv2.flip(frame, 1)
    if scale != 1:
        interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        preview = cv2.resize(preview, None, fx=scale, fy=scale, interpolation=interpolation)
    if lanes is not None:
        # Convert the detector's frame-height units into mirrored preview pixels.
        center = lanes.neutral.hip_x
        boundary = Lanes.ENTER * lanes.neutral.torso
        for offset in (-boundary, boundary):
            x = round((0.5 + (center + offset) * camera_height / camera_width) * preview.shape[1])
            if 0 < x < preview.shape[1]:
                cv2.line(preview, (x, 0), (x, preview.shape[0]), (99, 110, 108), 1)
    draw_skeleton(preview, pose.points)
    padding = max(0, 800 - preview.shape[1])
    canvas = cv2.copyMakeBorder(
        preview, 151, 50, padding // 2, padding - padding // 2,
        cv2.BORDER_CONSTANT, value=(24, 24, 24),
    )
    height, width = canvas.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(canvas, "BODY CONTROLLER", (16, 29),
                font, 0.70, (255, 255, 255), 2, cv2.LINE_AA)
    framing = "Full body in view" if pose.motion is not None else "Show your head and both feet"
    cv2.putText(canvas, f"{framing}  |  Camera {camera_width}x{camera_height}", (16, 55), font, 0.53,
                (210, 210, 210), 1, cv2.LINE_AA)
    cv2.putText(canvas, message, (16, 83), font, 0.56, (245, 245, 245), 1, cv2.LINE_AA)
    column_width = (width - 48) // 3
    for index, lane in enumerate(Lane):
        x = 16 + index * (column_width + 8)
        active = pose.motion is not None and lanes is not None and lanes.current is lane
        cv2.rectangle(canvas, (x, 101), (x + column_width, 134),
                      (112, 218, 112) if active else (55, 55, 55), -1)
        label = f"{lane.name}  [YOU]" if active else lane.name
        cv2.putText(canvas, label, (x + 12, 123), font, 0.55,
                    (20, 33, 22) if active else (218, 218, 218), 1, cv2.LINE_AA)
    if phone is None:
        status = "DRY RUN | No phone input"
        if detected is not None:
            status += f" | Detected: {detected.upper()}"
        controls = "C set center  |  SPACE pause/resume  |  Q quit"
    else:
        status = phone.status
        if phone.last_sent is not None:
            status += f" | Sent: {phone.last_sent.upper()}"
        controls = "C set center  |  A arm/disarm  |  SPACE pause  |  Q quit"
    cv2.putText(canvas, status, (16, height - 29), font, 0.55,
                (150, 248, 177) if phone and phone.armed else (180, 214, 249), 1, cv2.LINE_AA)
    cv2.putText(canvas, controls, (16, height - 9), font, 0.53,
                (210, 210, 210), 1, cv2.LINE_AA)
    return canvas


def run_preview(camera, base_options, phone: PhoneLink | None, *, jump: bool) -> None:
    gate = FramingGate()
    arm_requested = False
    calibration: CenterCalibration | None = None
    gestures: Gestures | None = None
    lanes: Lanes | None = None
    game_lane = Lane.CENTER
    pose = PoseFrame()
    last_pose = float("-inf")
    last_good = float("-inf")
    detected: Swipe | None = None
    pending_vertical: tuple[Swipe, float] | None = None
    dry_paused = False
    message = "Press C, then stand still in the center."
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
                fresh_frame = result is not None and 0 <= now - result[1] <= STALE_AFTER
                if fresh_frame and result is not None:
                    pose, last_pose = result
                    if pose.motion is not None:
                        last_good = last_pose
                tracked = pose.motion is not None and now - last_pose <= STALE_AFTER

                if phone is not None:
                    was_armed = phone.armed
                    sent = phone.update()
                    if sent is not None:
                        game_lane = after_swipe(game_lane, sent)
                    if phone.armed and not was_armed:
                        if not tracked or pose.motion is None or lanes is None or not lanes.centered(pose.motion):
                            phone.disarm("Stand upright in the center and press A to retry.")
                        else:
                            game_lane = Lane.CENTER
                            lanes.reset()
                            if gestures is not None:
                                gestures.reset()
                            message = "Move between lanes. Squat to roll; jump to jump."
                    elif was_armed and not phone.armed:
                        message = "Put the runner back in the middle before re-arming."
                    if phone.armed and not tracked and now > last_good + 1.2:
                        phone.disarm("Tracking lost. Center yourself and the runner, then press A.")
                        message = "Step back into view to resume."

                if calibration is not None:
                    if now >= calibration.deadline:
                        calibration = None
                        message = "Press C and stand still with your head and feet in view."
                    elif fresh_frame and pose.motion is not None:
                        center = calibration.observe(pose.motion, last_pose)
                        if center is not None:
                            calibration = None
                            lanes, gestures = Lanes(center), Gestures(center, jump=jump)
                            game_lane = Lane.CENTER
                            message = ("Start a centered game run, press A, then step back."
                                       if phone else "Ready. Try left, center, right, squat, or jump.")

                if arm_requested:
                    centered = tracked and pose.motion is not None and lanes is not None and lanes.centered(pose.motion)
                    framing = gate.poll(now, centered)
                    if framing == "ready":
                        if phone is not None:
                            phone.toggle(now)
                        arm_requested = False
                    elif framing == "expired":
                        message = "Center position not detected. Press A to try again."
                        arm_requested = False
                    else:
                        message = "Step back and stand in your calibrated center."

                if not tracked:
                    pending_vertical = None
                    if gestures is not None:
                        gestures.reset()
                    if lanes is not None:
                        lanes.suspend()

                lateral = None
                active = phone.armed if phone is not None else not dry_paused
                if tracked and fresh_frame and pose.motion is not None and lanes is not None:
                    selected = lanes.observe(pose.motion, last_pose)
                    if active and gestures is not None:
                        vertical = gestures.observe(pose.motion, last_pose)
                        if vertical is not None:
                            pending_vertical = (vertical, last_pose)
                        if lanes.settled:
                            lateral = toward(game_lane, selected)
                if pending_vertical is not None and (
                    not active or now - pending_vertical[1] > MAX_SWIPE_AGE
                ):
                    pending_vertical = None
                action = pending_vertical or ((lateral, last_pose) if lateral is not None else None)
                if action is not None:
                    swipe, captured = action
                    if phone is None:
                        game_lane = after_swipe(game_lane, swipe)
                        detected = swipe
                        pending_vertical = None
                    elif phone.send(swipe, captured, now):
                        pending_vertical = None
                if phone is not None:
                    phone.monitor(now)
                cv2.imshow(WINDOW, hud(frame, pose if now - last_pose <= STALE_AFTER else PoseFrame(),
                                       lanes, message=message, phone=phone, detected=detected))
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q"), ord("Q")) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if key in (ord("c"), ord("C")):
                    gestures = lanes = detected = pending_vertical = None
                    arm_requested = dry_paused = False
                    if phone is not None:
                        phone.disarm("Disarmed during calibration.")
                    calibration = CenterCalibration(now)
                    message = "Step back and stand still in the center for one second."
                elif key == ord(" "):
                    arm_requested = False
                    pending_vertical = None
                    if gestures is not None:
                        gestures.reset()
                    if phone is None:
                        dry_paused = not dry_paused
                        message = "Paused. Press SPACE to resume." if dry_paused else "Preview resumed."
                    else:
                        phone.disarm("Paused. Center yourself and the runner, then press A.")
                elif key in (ord("a"), ord("A")) and phone is not None:
                    if arm_requested or phone.armed or phone.arming:
                        arm_requested = False
                        pending_vertical = None
                        phone.disarm("Disarmed. Center yourself and the runner, then press A.")
                    elif lanes is not None:
                        arm_requested = True
                        gate.start(now)
                    else:
                        phone.status = "Press C to set your center before arming."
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
