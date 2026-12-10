# Build plan: Subway Surfers body controls

## What we are proving

A player can control the unmodified Subway Surfers app using their body. The live proof is left → center → right, then a squat that makes the runner roll and a jump that makes the runner jump. The game still auto-runs. The earlier cadence and Chase Meter experiment is parked and is not used by the controller.

## MVP and stretch

- **Core:** One Windows laptop, one player, one USB-connected Android phone, and one foreground game. A standalone HUD shows the skeleton, selected body lane, and most recent swipe.
- **Must ship:** Stand to calibrate. Select left, center, and right by position; squat to roll and jump to jump. Re-arm from the center after a crash or lane mismatch.
- **Optional polish:** Phone mirroring. No accounts, game clone, pace gate, or on-phone companion app in this pass.

## Architecture

1. **Camera and pose:** Use a local Python process with OpenCV for webcam capture and drawing. Drain the camera continuously; a separate MediaPipe Pose Landmarker Lite worker analyzes the latest frame, and the HUD draws on the matching source frame. Keep just the latest raw frame and latest pose result; carry a monotonic timestamp from the webcam read through gesture dispatch.
2. **Movement:** Translate camera landmarks into three body zones and two timestamped vertical gestures. Keep camera and MediaPipe calls out of the gesture logic so fixed landmark sequences can test it.
3. **Phone output:** Use a selected device and `adb shell input swipe`. Verify the app is in the foreground, keep at most one swipe in flight, and discard stale gestures. Advance the runner-lane estimate only after ADB accepts a lateral swipe. Do not treat that as proof that the game acted.
4. **HUD:** Show the skeleton, body lane, pose status, last swipe, and arming status. Dry-run never sends phone input. Use the phone display directly or mirror it; the mirror is never an input dependency.

### Movement rules

Start upright in the middle, with head, hips, knees, and feet visible. Capture roughly one second of steady stance and scale thresholds by torso size.

- **Lanes:** Three fixed zones use the player's mirrored horizontal hip position. Hold a position briefly to select it; returning to the middle selects center. Move at most one lane per command and re-evaluate the latest pose before sending another.
- **Squat:** Detect a drop from the calibrated hip height with both feet grounded. Send one down swipe on descent, not repeatedly while held.
- **Jump:** Require a quick rise and both feet lifting. Send one up swipe, and don't count landing as a squat.
- **Arming:** The player confirms an active game run by pressing **A**. Both the player and runner must start centered. The controller does not read the runner's lane or distinguish a menu from an active run inside the game. Stop sending on manual pause, focus loss, device loss, or sustained tracking loss; the player explicitly re-arms after recovery.

## Build order for 12 hours

Use the [milestone checklist](milestones.md) for phase order, exit checks, and fallback decisions. Use this plan for implementation details and the full acceptance criteria.

## Acceptance checks

- **Real device:** Verify left → center → right and right → center → left as well as roll and jump. Standing in one lane or holding a squat should not repeat a swipe.
- **Recovery:** Disconnect USB mid-round, leave the camera frame, and stop the app while armed. There must be no burst of old commands on recovery, and neither reconnection nor a newly visible pose should silently re-arm the controller.
- **Latency:** Compare a recording or side-by-side view of the movement and phone response on the actual demo rig. Instrument capture-to-gesture and command dispatch/completion times to locate delays, but don't treat ADB completion as the time the game reacts. Use visible game response when deciding if it is playable.
- **Dry-run:** Run deterministic gesture and lane tests without a camera or phone. Show dry-run as simulated output only.

## References and unverified assumptions

- [Official Subway Surfers controls](https://sybo.helpshift.com/hc/en/5-subway-surfers/faq/205-basics/)
- [Android Debug Bridge](https://developer.android.com/tools/adb)
- [MediaPipe Tasks setup for Python](https://developers.google.com/edge/mediapipe/solutions/setup_python) and [Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker/python)
- The laptop runs Windows and Python 3.14.7. All four manual USB swipes passed on the Galaxy A52; see the [runbook](phone-and-demo.md#1-prove-a-swipe-on-the-physical-phone) for exact commands. ADB is installed in the Windows Android SDK but not on PATH. The preview defaults to camera-only dry-run; `--phone` enables output after explicit arming. Live responsiveness still needs a player retest. scrcpy is optional.
