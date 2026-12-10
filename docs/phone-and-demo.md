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

- Place the laptop so the webcam can see the player's head through feet during both a march and a lateral step. Check that the player is still in frame while ducking.
- As an optional presentation step, use [scrcpy](https://github.com/Genymobile/scrcpy) to mirror the same phone next to the laptop's Chase Meter. If mirroring fails, use the phone screen directly; mirroring isn't how control signals are delivered.
- Open the game, then run `.\.venv\Scripts\python.exe -m workout_controller --phone` in PowerShell from the project directory. Verify the skeleton is aligned and calibrate with **C**. Use the same command without `--phone` for optional dry-run diagnostics.
- Let calibration finish before starting a game. Start the phone run manually, then press **A** in the controller window to arm. A successful swipe is shown as `Sent` in the HUD; verify the action on the phone itself. Use **A** or **Space** to disarm before returning to menus. The controller checks Android foreground focus, but cannot distinguish a live run from a menu inside Subway Surfers.

## 3. Live demo

1. **Start a real run.** Show the game alongside the Chase Meter, then take your hands away from the phone.
2. **Make a real dodge.** Sidestep or duck and show the runner visibly respond.
3. **Show the workout mechanic.** March hands-free until the meter is steady. Stop past the grace period so it drops, then resume until it recovers. Do this early in the run where the game is easiest.
4. **Name the boundary.** “The phone handles the game. This meter is our workout challenge.” If showing round end or rest, point out that it disarms the controller but does not stop or change the stock game.

If the stock game crashes before the stop/resume moment, disarm, restart the game, and explicitly arm again. If mirroring fails, show the phone directly. If USB fails, use **labeled dry-run** to show live CV and the Chase Meter without claiming the phone is being controlled. If the webcam fails, a labeled recording of a previously verified run is a better fallback than presenting keyboard inputs as live CV.
