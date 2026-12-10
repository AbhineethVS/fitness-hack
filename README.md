# Subway Surfers Workout Controller

Play the regular Android version of Subway Surfers with your body. A Windows laptop webcam reads your movements and sends swipe gestures to your phone over USB. A separate **Chase Meter** gives you a reason to keep jogging or marching in place: hold your pace to stay ahead, slow down and the guard closes in, or recover before the meter runs out.

**Status:** all four manual USB swipes passed on the Galaxy A52. The prototype now has a live skeleton, a camera-only dry-run, and Android output. The first live body-to-game run is still to be verified.

## What controls what

- **Subway Surfers** owns its music, runner, obstacles, swipe handling, and in-game score. The project does not modify the Android app or ship any of its assets.
- **The laptop controller** owns movement detection, swipe delivery, and the workout round. Its Chase Meter is independent of the game's guard and game-over state.
- **Jogging or marching** sustains the Chase Meter. **Sidesteps, ducks, and jumps** map to the game's four swipes.
- **Mirror the phone if useful.** The game can stay on the phone or be shown next to the Chase Meter on the laptop. Mirroring is not required for control.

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

1. With the laptop preview focused, press **C**, then step back until your whole body and its skeleton are visible. Stand still until the header switches to **MARCH**, then march comfortably in place. The HUD shows each detected footstep and its count. Calibration normally takes eight seconds of marching and gives you extra time if you start slowly.
2. When calibration finishes, the meter waits. Start a game run on the phone, then press **A** on the laptop and step back into frame to arm. Side-step left/right to switch lanes, duck to roll, and jump to jump. March in place for the meter; normal marching should not send swipes.
3. Use **A** to disarm, **Space** to pause, or **Q** to quit. Disarm before returning to the game's menus. If tracking or USB is lost, fix it, start or resume a phone run, and press **A** again. The app can verify the game is in front, but not whether it's in a run or on a menu.

Use `--no-jump` if marching bounce causes false jumps, `--serial` to select among multiple devices, or `--check-phone` to check the connection and foreground game without sending input.

### Try the camera-only preview

```powershell
.\.venv\Scripts\python.exe -m workout_controller
```

Press **C**, then step back until your full body is visible. Stand still until the header switches to **MARCH**. Keep both feet in view and lift them one at a time; the HUD shows which steps count. When the meter starts, march, stop until it drains, and resume to bring it back up. **Space** pauses or resumes; **Q** quits.

The app requests `1280x720` at launch, and the HUD shows the actual camera resolution. If the wrong camera opens, try `--camera 1`. On a slow camera, try `--resolution 640x480`. Use `--check-camera` for a one-frame camera and model check without a preview window.

The preview needs no phone and shows the last detected gesture without sending it. It processes frames locally and does not save them. Run the automated tests with `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.

## Project docs

- [Milestones](docs/milestones.md): 12-hour checklist, exit checks, and what to do if a phase is blocked.
- [Build plan](docs/build-plan.md): scope, architecture, calibration, and acceptance tests.
- [Phone setup and demo runbook](docs/phone-and-demo.md): Android swipe smoke test, practical setup, and the live demo sequence.
- [Project rules](.cursor/rules/workout-controller.mdc): persistent implementation guidance for Grok Build.

Next checkpoint: verify a dodge and the march → stop → march loop during one actual game run. This is an unofficial prototype, not a feature or integration from SYBO.
