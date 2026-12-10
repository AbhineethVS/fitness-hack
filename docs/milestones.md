# Milestones

**Current checkpoint: live body-control test.** All four manual phone swipes passed. The skeleton preview and armed Android input are implemented; test left → center → right, squat, and jump during a real run. The earlier cadence experiment is parked.

## 1. Prove phone control · hours 0–1

- [x] Locate Android Platform Tools, connect the phone over USB, and confirm the authorized device appears in `adb devices -l`.
- [x] Start a real run and visibly jump via the [manual up swipe](phone-and-demo.md#1-prove-a-swipe-on-the-physical-phone).
- [x] Visibly change lanes left and right and roll via the remaining manual swipe commands. The [runbook](phone-and-demo.md#1-prove-a-swipe-on-the-physical-phone) records the working coordinates and duration.
- **Exit check:** All four manual swipes visibly cause the expected action on the phone.
- **If blocked:** Debug USB authorization, screen coordinates, or the game state. Continue with dry-run if needed, but leave the real-device milestone open.

## 2. Prove movement tracking · hours 1–3

- [x] Open the laptop camera and feed a real `640x480` frame through the live pose model.
- [x] Implement one-second standing calibration, a skeleton overlay, and a camera-only preview.
- [x] Test three lanes, jump, squat, and tracking gaps with scripted input.
- [ ] Verify on the live preview that the skeleton stays visible across all three zones and during squat and jump.
- **Exit check:** The lane highlight returns to center when the player returns to center, and each deliberate vertical gesture is detected once.

## 3. Connect movement to the game · hours 3–6

- [x] Route lane changes, squat, and jump to the selected phone when armed.
- [x] Test gesture debouncing, one relative swipe at a time, and explicit arming.
- [ ] Verify on the physical phone that each camera gesture produces the intended action.
- **Exit check:** During one live run, the runner mirrors left → center → right, rolls on a squat, and jumps on a jump.

## 4. Make it reliable · hours 6–9

- [ ] On the demo rig, aim for at least 9 correct responses out of 10 attempts per gesture. Check that holding a lane or squat does not send repeated swipes.
- [ ] Disconnect USB and step out of frame while armed. Verify that pending input is discarded and the controller doesn't silently re-arm.
- [ ] Compare movement to visible phone response on the actual setup. Tune swipe duration or tight gesture thresholds only where testing shows a problem.
- **Exit check:** The core loop is repeatable, and a failure never sends delayed or duplicate swipes.

## 5. Rehearse and freeze scope · hours 9–12

- [ ] Arrange phone and HUD side by side, with optional mirroring. Make the active lane and arming status readable from a distance.
- [ ] Rehearse the [live demo](phone-and-demo.md#3-live-demo) from a cold start and practice restarting after an in-game crash.
- [ ] Prepare a labeled dry-run fallback if USB fails, and a recording of a verified run if one is available.
- **Exit check:** Deliver the lane changes, squat, and jump twice in rehearsal. Freeze features and reserve remaining time for setup and demo fixes.
