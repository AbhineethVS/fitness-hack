# Subway Surfers Workout Controller

Play the regular Android version of Subway Surfers with your body. A Windows laptop webcam reads your movements and sends swipe gestures to your phone over USB. A separate **Chase Meter** gives you a reason to keep jogging or marching in place: hold your pace to stay ahead, slow down and the guard closes in, or recover before the meter runs out.

**Status:** all four manual USB swipes were verified on the Galaxy A52. The camera-only Chase Meter is available for Phase 2 testing. It does not send phone inputs yet.

## What controls what

- **Subway Surfers** owns its music, runner, obstacles, swipe handling, and in-game score. The project does not modify the Android app or ship any of its assets.
- **The laptop controller** owns movement detection, swipe delivery, and the workout round. Its Chase Meter is independent of the game's guard and game-over state.
- **Jogging or marching** sustains the Chase Meter. **Sidesteps and ducks** send the same swipes a player would make on-screen. A deliberate jump is planned after the core loop works.
- **Mirror the phone if useful.** The game can stay on the phone or be shown next to the Chase Meter on the laptop. Mirroring is not required for control.

## Try the camera-only preview

From the project directory in PowerShell, create the environment and cache the official pose model once:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m workout_controller --download-model
```

Then launch the preview:

```powershell
.\.venv\Scripts\python.exe -m workout_controller
```

Step back until your full body is visible and press **C**. Stand still for two seconds, then march at a comfortable pace for eight seconds. When the meter starts, march, stop until it drains, and resume to bring it back up. **Space** pauses or resumes; **Q** quits. If the wrong camera opens, add `--camera 1`. Use `--check-camera` for a one-frame camera and model check without a preview window.

The preview needs no phone. It processes frames locally and does not save them. Run the independent cadence and session tests with `py -m unittest discover -s tests -v`.

## Project docs

- [Milestones](docs/milestones.md): 12-hour checklist, exit checks, and what to do if a phase is blocked.
- [Build plan](docs/build-plan.md): scope, architecture, calibration, and acceptance tests.
- [Phone setup and demo runbook](docs/phone-and-demo.md): Android swipe smoke test, practical setup, and the live demo sequence.
- [Project rules](.cursor/rules/workout-controller.mdc): persistent implementation guidance for Grok Build.

Next checkpoint: verify the march → stop → march loop on the live webcam. This is an unofficial prototype, not a feature or integration from SYBO.
