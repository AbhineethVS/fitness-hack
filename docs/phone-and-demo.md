# Android setup and demo runbook

**Verified:** All four manual USB swipes worked on a Galaxy A52 (`1080x2400` portrait) using the coordinates and 90 ms duration below. Live webcam-to-phone control still needs a player test.

## 1. Prove a swipe on the physical phone

You need an Android phone with the regular Subway Surfers app installed, a USB data cable, and the laptop that will run CV. Use the existing [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools) installation, or install it if missing. Enable USB debugging in Android Developer options, connect the unlocked phone, and accept its laptop authorization prompt. Root is not required.

In PowerShell:

```powershell
# Only needed if adb isn't on PATH and you use the default Windows SDK location:
Set-Alias -Name adb -Value "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"

adb devices -l
$serial = 'REPLACE_WITH_YOUR_PHONE_SERIAL'
adb -s $serial shell wm size
```

Select the phone listed as `device`. If display size lists both physical and override sizes, use the active override as your starting point. Keep the phone in portrait. Open Subway Surfers and **start a run manually**. Commands are touchscreen swipes to the foreground app, not commands specific to Subway Surfers.

Example coordinates for an active `1080x2400` portrait display; adapt them for other displays. Swipes start near the center, away from the system navigation edges. Android's screen coordinates increase downward:

```powershell
# Up: jump
adb -s $serial shell input swipe 540 1350 540 850 90
# Down: roll
adb -s $serial shell input swipe 540 1050 540 1550 90
# Left and right: move by one lane
adb -s $serial shell input swipe 760 1200 320 1200 90
adb -s $serial shell input swipe 320 1200 760 1200 90
```

Try each direction separately during active gameplay, with room in the run to see it happen. A left swipe from the leftmost lane won't visibly move the runner, and down during a jump can cancel the jump instead of rolling. Record which coordinates and swipe duration register on this phone before wiring up CV. A successful command exit is not proof that the runner responded.

If `adb devices -l` is empty, check the data cable and USB port. `unauthorized` means the phone hasn't accepted the prompt. If the device is listed but the game doesn't respond, check that it's unlocked, in a live run, and that the swipe travels far enough in the correct direction. Try a slower swipe to distinguish a recognition problem from a connection issue.

## 2. Stage the laptop and game

- Place the laptop so the webcam can see the player's head through feet in all three zones. Check that the player is still in frame while squatting and jumping.
- As an optional presentation step, use [scrcpy](https://github.com/Genymobile/scrcpy) to mirror the phone next to the HUD. If mirroring fails, use the phone screen directly.
- Open the game, then run `.\.venv\Scripts\python.exe -m workout_controller --phone` from the project directory. Press **C**, step back, and stand in the center for about a second. Omit `--phone` for dry-run.
- Start the game with the runner in the middle. Press **A** and step back into the calibrated center. The HUD shows `Sent` after a swipe; verify the action on the phone. Disarm with **A** or **Space** before returning to menus. The foreground check cannot tell gameplay from a menu inside Subway Surfers.

### Check responsiveness

1. Use the physical phone screen first. If it responds before the laptop mirror, try `scrcpy --no-control --max-size=1280 --max-fps=30 --no-audio` for a lighter mirror.
2. Compare the body lane highlight or `Detected` label with the phone's response. If detection is late, improve lighting so the camera can use shorter exposures and keep head and feet visible. Use `--profile-camera` with the preview closed to compare modes.
3. If detection is quick but the game lags, note the HUD's `frame to dispatch` and `ADB` timings. Try `--swipe-ms 55` for all four directions and use the default 90 ms if any stop registering. These timings end at ADB completion, not the game's reaction; if possible, use a side-view recording of player and physical phone to measure that separately.

## 3. Live demo

1. **Start a real run.** Show the game alongside the skeleton preview, center both the runner and yourself, and arm.
2. **Show all three lanes.** Move left, return to center, then move right. Verify the lane on the phone, not just the HUD highlight.
3. **Show both vertical gestures.** Squat while the runner is grounded to show a roll; then jump.

If the stock game crashes or the game lane and body lane get out of sync, disarm, center the runner and yourself, and explicitly arm again. If USB fails, use **labeled dry-run** without claiming the phone is being controlled.
