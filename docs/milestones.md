# Milestones

**Current phase: 2 — Prove movement tracking.** All four manual phone swipes passed. The local webcam preview and simulated pace tests are implemented; live march/stop/resume trials are still open. The hour ranges are timeboxes, not promises: move on when the exit check passes, and use the fallback if a timebox runs out.

## 1. Prove phone control · hours 0–1

- [x] Locate Android Platform Tools, connect the phone over USB, and confirm the authorized device appears in `adb devices -l`.
- [x] Start a real run and visibly jump via the [manual up swipe](phone-and-demo.md#1-prove-a-swipe-on-the-physical-phone).
- [x] Visibly change lanes left and right and roll via the remaining manual swipe commands. The [runbook](phone-and-demo.md#1-prove-a-swipe-on-the-physical-phone) records the working coordinates and duration.
- **Exit check:** An intentional left, right, and down command each visibly causes the expected action on the phone. Record the result of the up-swipe test separately; webcam jump detection is optional.
- **If blocked:** Debug USB authorization, screen coordinates, or the game state. Continue with dry-run if needed, but leave the real-device milestone open.

## 2. Prove movement tracking · hours 1–3

- [x] Open the laptop camera and feed a real `640x480` frame through the live pose model.
- [ ] Verify on the live preview that hips, knees, and feet stay visible during a duck and a sidestep.
- [x] Implement neutral stance and comfortable cadence calibration, pose status, and a camera-only Chase Meter. See [preview setup](../README.md#try-the-camera-only-preview).
- [x] Verify cadence, meter drain and recovery, and tracking-loss behavior with scripted input sequences.
- [ ] Run three march → stop → march trials. Verify that standing still and waving arms don't register as steady cadence.
- **Exit check:** Pace responds to all three stop/resume trials without mistaking arm motion for steps. Leaving the camera frame shows tracking loss instead of reporting that the player is still.
- **If blocked:** Demo a comfortable march rather than trying to distinguish running speeds; adjust camera framing before adding more detectors.

## 3. Complete the workout loop · hours 3–6

- [ ] Add countdown, chase, caught, rest, and manual pause. Wire the Chase Meter to calibrated pace.
- [ ] Verify left step, right step, and duck each produce one event in dry-run. Route those gestures to the selected phone once they pass.
- [ ] Add deterministic tests for meter drain, recovery, rest, loss of tracking, and re-arming.
- **Exit check:** In one live run, show a real dodge, stop long enough for the meter to drop, then resume and see the meter recover. The phone game and workout score remain separate.
- **If blocked:** Show a real dodge and workout recovery as two separate live steps before trying a continuous run.

## 4. Make it reliable · hours 6–9

- [ ] On the demo rig, aim for at least 9 correct responses out of 10 attempts per enabled gesture. Check that 30 seconds of ordinary marching do not send obstacle swipes.
- [ ] Disconnect USB and step out of frame while armed. Verify that the meter freezes, pending input is discarded, and the controller doesn't silently re-arm.
- [ ] Compare movement to visible phone response on the actual setup. Tune swipe duration or tight gesture thresholds only where testing shows a problem.
- **Exit check:** The core loop is repeatable, and a failure never sends delayed or duplicate swipes.
- **Stretch only:** Add jump if it can be distinguished from jogging bounce without regressing the core controls.

## 5. Rehearse and freeze scope · hours 9–12

- [ ] Arrange phone and HUD side by side, with optional mirroring. Make armed status, pace, and the Chase Meter readable from a distance.
- [ ] Rehearse the [live demo](phone-and-demo.md#3-live-demo) from a cold start and practice restarting after an in-game crash.
- [ ] Prepare a labeled dry-run fallback if USB fails, and a recording of a verified run if one is available.
- **Exit check:** Deliver the dodge → stop → recover sequence twice in rehearsal. Freeze features and reserve remaining time for setup and demo fixes.
