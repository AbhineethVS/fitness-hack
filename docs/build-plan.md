# Build plan: Subway Surfers with a Chase Meter

## What we are proving

A player can control the stock Subway Surfers app using their body, and sustained movement matters even between obstacles. The live proof is a single sequence: the player jogs or marches, stops long enough for the Chase Meter to drop, then resumes and recovers. At least one real dodge must be visible in the Android game.

The Android game still auto-runs. Our guard is a **companion overlay**, and its meter can end only our workout round and disarm the controller. It does not change the in-game guard, speed, score, or outcome. A synthetic wrong swipe is not the penalty: it could randomly save the player and would make controls untrustworthy.

## MVP and stretch

- **Core:** One Windows laptop, one player, one USB-connected Android phone, one foreground game. Run the existing game on the phone; a standalone laptop HUD shows the workout.
- **Must ship:** Real left and right swipes from lateral movement, real down swipe from a quick duck, and a Chase Meter that distinguishes continuing, stopping, and resuming movement. Prefer a brisk march for the demo if it reads more consistently than a jog. Prepare one 30-second chase followed by a 15-second rest.
- **Next:** Real up swipe from a deliberate jump. If ordinary jogging bounce keeps triggering it, disable jump for the demo rather than weakening the detector.
- **Optional polish:** Phone mirroring, one sound cue for danger, and a small active-time summary. No accounts, music integration, game clone, multi-person tracking, or on-phone companion app in this pass.

## Architecture

1. **Camera and pose:** Use a local Python process with OpenCV for webcam capture and drawing. MediaPipe Tasks Pose Landmarker Lite estimates one pose from live frames. Keep the latest result rather than queueing every frame; carry a monotonic capture timestamp through the detector.
2. **Movement:** Translate poses into timestamped events: `step_left`, `step_right`, `duck`, optional `jump`, and alternating `left_stride`/`right_stride`. Keep camera and MediaPipe calls out of the gesture logic so fixed landmark sequences can test it.
3. **Session:** Decide when the controller is armed, update pace and Chase Meter, and manage rest, tracking loss, manual pause, and round end. Test this with a fake clock and event stream. No pose frame, UI draw call, or ADB subprocess should be needed to run those tests.
4. **Phone output:** Map only the four obstacle gestures to `adb shell input swipe`. Use an explicitly selected device, a simple dry-run output that prints the would-be swipe, and a production ADB output. Keep at most one swipe in flight and drop stale gestures instead of replaying them. ADB must not block capture or the HUD.
5. **HUD:** Show phase, Chase Meter, pace relative to target, pose status, and last delivered gesture. Make armed/disarmed status visible. Keep a manual pause/disarm and a separate explicit resume. Use the phone screen directly or mirror it beside the HUD; the mirror is never an input dependency.

### Movement rules

Start with the player centered in frame, with head, hips, knees, and feet visible. Capture a neutral stance, then about 8–10 seconds at their comfortable jog or march. Estimate body scale from the torso to avoid hard-coding pixel distances. Check actual left/right motion during setup so a mirrored preview doesn't invert the controls.

- **Cadence:** Look for alternating knee lifts relative to the hips, with a minimum lift and a return before that leg can register again. Compare the recent cadence to the calibrated baseline, not to an absolute speed. Ignore repeated rises from the same leg, a single duck, and arm-only motion. Discard old stride history after pauses.
- **Sidestep:** Detect a deliberate horizontal hip displacement from the last settled position. Emit one relative swipe, then re-arm after the player settles. Don't try to infer the game's absolute lane from the player's position in the room.
- **Duck:** Detect a deliberate drop relative to the neutral pose with knee bend. Emit once on descent, not when standing back up. Don't translate steady crouching or ordinary jogging bounce into repeated rolls.
- **Jump:** If implemented, look for a fast upward motion at takeoff with both feet rising. Give jump and duck mutually exclusive thresholds and reject uncertain detections. If two obstacle gestures compete for the same frames, emit at most one confident gesture; cadence updates are independent.
- **Unclear pose:** Don't emit swipes on stale or low-confidence landmarks. Brief dropouts should not drain the meter; sustained tracking loss freezes the round, disarms the controller, and asks the player to step back into frame and explicitly resume.

### Chase Meter rules

- **Ready → calibration → countdown → chase.** Controls are off until the player has calibrated, confirmed they are in an active game run, and started the workout countdown.
- **Chase:** Start full. Target around 80% of the player's comfortable calibrated pace as a first tuning value. Meeting the target holds or slowly refills the meter; below-target effort drains it after a short grace period. Start with about two seconds of grace and tune on real motion. A quick dodge or brief tracking gap shouldn't cost a life.
- **Rest:** Survive the chase to enter a rest interval. Freeze the meter and disarm inputs. On the stock game, pause or restart manually as needed; the interval UI does not pause or resume Android for you. After rest, explicitly arm the next round with the game in an active run.
- **Caught:** At zero, show workout-round over and stop sending input. If Subway Surfers crashes first or leaves gameplay, the operator manually disarms before restarting. No game-state detection is assumed for the supervised MVP.
- **Manual pause or device loss:** Stop accepting new swipes immediately, clear pending gestures, and freeze the workout clock. An already sent swipe may finish. Require explicit re-arming after recovering the camera or reconnecting the phone.

## Build order for 12 hours

Use the [milestone checklist](milestones.md) for phase order, exit checks, and fallback decisions. Use this plan for implementation details and the full acceptance criteria.

## Acceptance checks

- **Real device:** Each supported gesture visibly causes the intended action on the physical phone. Test 10 deliberate attempts per gesture and aim for at least 9 correct. Repeat at a march; idle, arm waving, and ordinary marching should not send any obstacle swipes during a 30-second control run. If a gesture misses this bar, fix it or leave it disabled in the demo.
- **Workout:** In three march/stop/resume trials, the meter consistently holds while on pace, drains after the grace period, and recovers after resuming. Verify rest, round end, and pause don't continue counting active time or send swipes.
- **Recovery:** Disconnect USB mid-round, leave the camera frame, and stop the app while armed. There must be no burst of old commands on recovery, and neither reconnection nor a newly visible pose should silently re-arm the controller.
- **Latency:** Compare a recording or side-by-side view of the movement and phone response on the actual demo rig. Instrument capture-to-gesture and command dispatch/completion times to locate delays, but don't treat ADB completion as the time the game reacts. Use visible game response when deciding if it is playable.
- **Separation:** Demonstrate the workout meter dropping without claiming the stock game slowed down. Run the deterministic Chase Meter and gesture tests without a camera or phone.

## References and unverified assumptions

- [Official Subway Surfers controls](https://sybo.helpshift.com/hc/en/5-subway-surfers/faq/205-basics/)
- [Android Debug Bridge](https://developer.android.com/tools/adb)
- [MediaPipe Tasks setup for Python](https://developers.google.com/edge/mediapipe/solutions/setup_python) and [Pose Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker/python)
- The laptop runs Windows and Python 3.14.7. All four manual USB swipes passed on the Galaxy A52; see the [runbook](phone-and-demo.md#1-prove-a-swipe-on-the-physical-phone) for exact commands. ADB is installed in the Windows Android SDK but not on PATH. The preview defaults to camera-only dry-run; `--phone` enables output after explicit arming. Live cadence and gesture tuning still needs a player in frame. scrcpy is optional and was not on PATH when checked.
