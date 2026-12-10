# Subway Surfers Body Controller

Play the regular Android version of Subway Surfers with your body. A Windows laptop webcam reads your movements and sends swipe gestures to your phone over USB. Move between **left, center, and right**; **squat** to roll and **jump** to jump. No jogging or pace calibration is required.

**Status:** all four manual USB swipes passed on the Galaxy A52. Live body input has reached the game; responsiveness and the full gesture sequence still need a live retest.

## What controls what

- **Subway Surfers** owns its music, runner, obstacles, swipe handling, and in-game score. The project does not modify the Android app or ship any of its assets.
- **The laptop controller** draws the skeleton and translates body positions into relative swipes. It estimates the runner's current lane from successful commands; it does not read the game's lane.
- **Stand in the middle to calibrate.** After a crash, manual swipe, or lane mismatch, put the runner and yourself back in the middle before arming again.
- **Mirror the phone if useful.** The game can stay on the phone or be shown next to the skeleton preview. Mirroring is not required for control.

## Run the controller

From the project directory in PowerShell, create the environment and cache the official pose model once:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m workout_controller --download-model
```

### Play on the phone

Connect and unlock the Android phone, accept USB debugging, and open Subway Surfers. Then run:

```powershell
.\.venv\Scripts\python.exe -m workout_controller --phone
```

1. With the preview focused, press **C**. Step back until your full body is visible and stand upright in the middle for about one second.
2. Start a fresh run so the runner is in the middle. Press **A** in the preview and step back into your calibrated center. Once **ARMED** appears, move left, back to center, then right. Squat to roll or jump to clear an obstacle.
3. Use **A** or **Space** to disarm, or **Q** to quit. Center yourself and the runner before re-arming. The controller checks Android foreground focus, but cannot distinguish a live run from a menu inside Subway Surfers.

Use `--no-jump` to disable jumps, `--serial` to select among multiple devices, or `--check-phone` to check the connection and foreground game without sending input.

### If controls feel delayed

- Try a few moves while looking at the **phone itself** to rule out mirror delay. Face a light source so the webcam can use a shorter exposure.
- Watch **Detected**, **Sent**, and the timing row. `Frame to pose` starts when OpenCV returns a frame. The last swipe breaks down frame-to-dispatch and the ADB round trip; neither measures when the runner reacts or how long it took to start the gesture.
- Try `--swipe-ms 55` for shorter swipes; return to the default `90` if the game misses any.
- Run `--profile-camera` with the preview closed to compare camera and pose update rates. You can compare `--camera-backend msmf` against the default Windows DirectShow path. A higher camera read rate doesn't necessarily mean more distinct frames or faster pose updates.

### Try the camera-only preview

```powershell
.\.venv\Scripts\python.exe -m workout_controller
```

Press **C**, then step back and stand still in the middle. Try the three lanes and watch the highlighted label. Try squatting and jumping to see the last detected action. **Space** pauses or resumes; **Q** quits.

The app requests `1280x720` at launch, and the HUD shows the actual camera resolution. If the wrong camera opens, try `--camera 1`. On a slow camera, try `--resolution 640x480`. Use `--check-camera` for a one-frame camera and model check without a preview window.

The preview needs no phone and shows the last detected gesture without sending it. It processes frames locally and does not save them. Run the automated tests with `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.

## Project docs

- [Milestones](docs/milestones.md): 12-hour checklist, exit checks, and what to do if a phase is blocked.
- [Build plan](docs/build-plan.md): scope, architecture, calibration, and acceptance tests.
- [Phone setup and demo runbook](docs/phone-and-demo.md): Android swipe smoke test, practical setup, and the live demo sequence.
- [Project rules](.cursor/rules/workout-controller.mdc): persistent implementation guidance for Grok Build.

Next checkpoint: verify left → center → right, squat, and jump during an actual phone run. This is an unofficial prototype, not a feature or integration from SYBO.
