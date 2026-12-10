# Subway Surfers Workout Controller

Play the regular Android version of Subway Surfers with your body. A Windows laptop webcam reads your movements and sends swipe gestures to your phone over USB. A separate **Chase Meter** gives you a reason to keep jogging or marching in place: hold your pace to stay ahead, slow down and the guard closes in, or recover before the meter runs out.

**Status:** manual USB control verified for one upward swipe: the runner jumped on the physical phone. The remaining directions, webcam controller, and workout tracking are still unverified.

## What controls what

- **Subway Surfers** owns its music, runner, obstacles, swipe handling, and in-game score. The project does not modify the Android app or ship any of its assets.
- **The laptop controller** owns movement detection, swipe delivery, and the workout round. Its Chase Meter is independent of the game's guard and game-over state.
- **Jogging or marching** sustains the Chase Meter. **Sidesteps and ducks** send the same swipes a player would make on-screen. A deliberate jump is planned after the core loop works.
- **Mirror the phone if useful.** The game can stay on the phone or be shown next to the Chase Meter on the laptop. Mirroring is not required for control.

## Project docs

- [Milestones](docs/milestones.md): 12-hour checklist, exit checks, and what to do if a phase is blocked.
- [Build plan](docs/build-plan.md): scope, architecture, calibration, and acceptance tests.
- [Phone setup and demo runbook](docs/phone-and-demo.md): Android swipe smoke test, practical setup, and the live demo sequence.
- [Project rules](.cursor/rules/workout-controller.mdc): persistent implementation guidance for Grok Build.

Next checkpoint: verify manual left, right, and down swipes. This is an unofficial prototype, not a feature or integration from SYBO.
