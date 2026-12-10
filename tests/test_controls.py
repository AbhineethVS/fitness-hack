from concurrent.futures import Future
from dataclasses import replace
import subprocess
import unittest
from unittest.mock import Mock, patch

from workout_controller.android import Android, PhoneLink, screen_size, select_device
from workout_controller.gestures import CenterCalibration, Gestures, Lane, Lanes, Motion, Swipe, after_swipe, toward

STANDING = Motion(0.0, 0.53, 0.87, 0.87, 0.20)


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.detector = Gestures(STANDING)
        self.frame = 0

    def feed(self, motion, frames=1):
        actions = []
        for _ in range(frames):
            self.frame += 1
            action = self.detector.observe(motion, self.frame / 25)
            if action is not None:
                actions.append(action)
        return actions

    def test_duck_fires_on_descent_only(self):
        self.feed(STANDING, 10)
        self.assertEqual(self.feed(replace(STANDING, hip_y=0.61), 20), [Swipe.DOWN])
        self.assertEqual(self.feed(STANDING, 14), [])
        self.assertEqual(self.feed(replace(STANDING, hip_y=0.61), 15), [Swipe.DOWN])

    def test_slow_squat_counts_without_having_to_drop_fast(self):
        self.feed(STANDING, 5)
        detected = []
        for i in range(1, 21):
            detected += self.feed(replace(STANDING, hip_y=0.53 + 0.004 * i))
        self.assertEqual(detected, [Swipe.DOWN])

    def test_quick_grounded_descent_fires_early_once(self):
        self.feed(STANDING, 5)
        shallow = replace(STANDING, hip_y=0.56)
        early = replace(STANDING, hip_y=0.575)
        self.assertEqual(self.feed(shallow), [])
        self.assertEqual(self.feed(early), [Swipe.DOWN])
        self.assertEqual(self.feed(early, 10), [])

    def test_isolated_shallow_dip_does_not_trigger_early_squat(self):
        self.feed(STANDING, 5)
        self.assertEqual(self.feed(replace(STANDING, hip_y=0.575)), [])
        self.assertEqual(self.feed(STANDING, 5), [])

    def test_jump_fires_once_without_misreading_landing_as_duck(self):
        self.feed(STANDING, 10)
        jumping = replace(STANDING, hip_y=0.49, left_ankle_y=0.80, right_ankle_y=0.81)
        self.assertEqual(self.feed(jumping, 5), [Swipe.UP])
        self.assertEqual(self.feed(replace(STANDING, hip_y=0.59), 4), [])
        self.assertEqual(self.feed(STANDING, 15), [])

    def test_jump_can_be_disabled(self):
        self.detector = Gestures(STANDING, jump=False)
        self.feed(STANDING, 10)
        jumping = replace(STANDING, hip_y=0.49, left_ankle_y=0.80, right_ankle_y=0.81)
        self.assertEqual(self.feed(jumping, 8), [])

    def test_marching_does_not_send_swipes(self):
        for _ in range(10):
            self.assertEqual(self.feed(replace(STANDING, hip_y=0.51, left_ankle_y=0.76), 6), [])
            self.assertEqual(self.feed(STANDING, 6), [])
            self.assertEqual(self.feed(replace(STANDING, hip_y=0.51, right_ankle_y=0.76), 6), [])
            self.assertEqual(self.feed(STANDING, 6), [])

    def test_tracking_gap_does_not_turn_reacquisition_into_a_swipe(self):
        self.feed(STANDING, 10)
        self.frame += 20
        self.assertEqual(self.feed(replace(STANDING, hip_x=0.25), 6), [])


class LaneTests(unittest.TestCase):
    def test_center_calibration_only_needs_a_steady_standing_pose(self):
        calibration = CenterCalibration(0)
        for i in range(10):
            self.assertIsNone(calibration.observe(STANDING, i / 10))
        self.assertEqual(calibration.observe(STANDING, 1.0), STANDING)

    def test_calibration_restarts_when_player_changes_position(self):
        calibration = CenterCalibration(0)
        calibration.observe(STANDING, 0)
        for index in range(1, 11):
            self.assertIsNone(calibration.observe(STANDING, index / 12))
        shifted = replace(STANDING, hip_x=0.12)
        self.assertIsNone(calibration.observe(shifted, 0.9))
        for index in range(1, 10):
            self.assertIsNone(calibration.observe(shifted, 0.9 + index / 10))
        self.assertEqual(calibration.observe(shifted, 1.9), shifted)

    def test_three_lanes_hysteresis_and_recenter(self):
        lanes = Lanes(STANDING)
        self.assertEqual(lanes.observe(replace(STANDING, hip_x=-0.12), 0.0), Lane.CENTER)
        self.assertEqual(lanes.observe(replace(STANDING, hip_x=-0.12), 0.08), Lane.LEFT)
        self.assertEqual(lanes.observe(replace(STANDING, hip_x=-0.08), 0.2), Lane.LEFT)
        self.assertEqual(lanes.observe(replace(STANDING, hip_x=-0.08), 0.3), Lane.LEFT)
        self.assertEqual(lanes.observe(STANDING, 0.4), Lane.LEFT)
        self.assertEqual(lanes.observe(STANDING, 0.5), Lane.CENTER)
        self.assertEqual(lanes.observe(replace(STANDING, hip_x=0.12), 0.6), Lane.CENTER)
        self.assertEqual(lanes.observe(replace(STANDING, hip_x=0.12), 0.7), Lane.RIGHT)
        self.assertTrue(lanes.centered(STANDING))
        self.assertFalse(lanes.centered(replace(STANDING, hip_y=0.62)))

    def test_crossing_two_lanes_advances_only_one_confirmed_swipe_at_a_time(self):
        estimated = Lane.LEFT
        swipe = toward(estimated, Lane.RIGHT)
        self.assertEqual(swipe, Swipe.RIGHT)
        estimated = after_swipe(estimated, swipe)
        self.assertEqual(estimated, Lane.CENTER)
        self.assertEqual(toward(estimated, Lane.RIGHT), Swipe.RIGHT)
        self.assertEqual(toward(estimated, Lane.LEFT), Swipe.LEFT)  # Player changed direction.
        self.assertIsNone(toward(estimated, Lane.CENTER))
        self.assertEqual(after_swipe(estimated, Swipe.DOWN), estimated)

    def test_two_camera_frames_confirm_a_lane_without_waiting_for_a_third(self):
        lanes = Lanes(STANDING)
        left = replace(STANDING, hip_x=-0.12)
        self.assertEqual(lanes.observe(left, 1.0), Lane.CENTER)
        self.assertEqual(lanes.observe(STANDING, 1.034), Lane.CENTER)
        self.assertEqual(lanes.observe(left, 1.068), Lane.CENTER)
        self.assertEqual(lanes.observe(left, 1.102), Lane.LEFT)


class AndroidTests(unittest.TestCase):
    def test_device_selection_rejects_ambiguous_or_unauthorized_devices(self):
        self.assertEqual(select_device("A device model:phone\n", None), "A")
        self.assertEqual(select_device("A device\nB device\n", "B"), "B")
        with self.assertRaisesRegex(RuntimeError, "Multiple"):
            select_device("A device\nB device\n", None)
        with self.assertRaisesRegex(RuntimeError, "allow USB debugging"):
            select_device("A unauthorized\n", None)

    def test_swipe_scales_and_checks_foreground_in_same_command(self):
        size = screen_size("Physical size: 1080x2400\nOverride size: 540x1200\n")
        adapter = Android("adb", "TEST", size)
        with patch("workout_controller.android.adb_command") as run:
            run.return_value = subprocess.CompletedProcess([], 0)
            adapter.swipe(Swipe.LEFT)
            executable, flag, serial, shell, command = run.call_args.args
            self.assertEqual((executable, flag, serial, shell), ("adb", "-s", "TEST", "shell"))
            self.assertIn("com[.]kiloo[.]subwaysurf/", command)
            self.assertIn("then input swipe 380 600 160 600 90; else exit 42", command)
            run.return_value = subprocess.CompletedProcess([], 42)
            with self.assertRaisesRegex(RuntimeError, "not in front"):
                adapter.swipe(Swipe.RIGHT)

    def test_shorter_swipe_uses_same_focus_gate(self):
        adapter = Android("adb", "TEST", (1080, 2400), swipe_ms=55)
        with patch("workout_controller.android.adb_command", return_value=subprocess.CompletedProcess([], 0)) as run:
            adapter.swipe(Swipe.UP)
        command = run.call_args.args[-1]
        self.assertIn("com[.]kiloo[.]subwaysurf/", command)
        self.assertIn("then input swipe 540 1350 540 850 55; else exit 42", command)


class ManualExecutor:
    def __init__(self):
        self.jobs = []

    def submit(self, fn, *args):
        future = Future()
        self.jobs.append((future, fn, args))
        return future

    def complete(self):
        future, fn, args = self.jobs.pop(0)
        if not future.set_running_or_notify_cancel():
            return
        try:
            future.set_result(fn(*args))
        except RuntimeError as error:
            future.set_exception(error)

    def shutdown(self, **_kwargs):
        pass


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.android = Mock(spec=Android)
        self.executor = ManualExecutor()
        self.now = 0.0
        with patch("workout_controller.android.ThreadPoolExecutor", return_value=self.executor):
            self.link = PhoneLink(self.android, clock=lambda: self.now)

    def arm(self):
        self.link.toggle(0.0)
        self.assertFalse(self.link.armed)
        self.executor.complete()
        self.link.update()
        self.assertTrue(self.link.armed)

    def test_fresh_arm_single_swipe_and_no_backlog(self):
        self.link.send(Swipe.LEFT, 0, 0)
        self.assertEqual(len(self.executor.jobs), 0)
        self.arm()
        self.link.send(Swipe.RIGHT, 0, 0.4)  # Stale pose result.
        self.link.send(Swipe.LEFT, 0.5, 0.55)
        self.link.send(Swipe.DOWN, 0.6, 0.62)  # Previous swipe still pending.
        self.assertEqual(len(self.executor.jobs), 1)
        self.now = 0.56
        self.android.swipe.side_effect = lambda _: setattr(self, "now", 0.75)
        self.executor.complete()
        self.assertEqual(self.link.update(), Swipe.LEFT)
        self.assertIsNone(self.link.update())
        self.android.swipe.assert_called_once_with(Swipe.LEFT)
        self.assertEqual(self.link.last_sent, Swipe.LEFT)
        self.assertAlmostEqual(self.link.last_timing.capture_to_dispatch, 0.06)
        self.assertAlmostEqual(self.link.last_timing.adb, 0.19)

    def test_pose_expiring_before_worker_dispatch_is_never_sent(self):
        self.arm()
        self.assertTrue(self.link.send(Swipe.LEFT, 0.5, 0.55))
        self.now = 0.8
        self.executor.complete()
        self.assertIsNone(self.link.update())
        self.assertTrue(self.link.armed)
        self.android.swipe.assert_not_called()
        self.assertIsNone(self.link.last_timing)

    def test_disarm_discards_pending_swipe(self):
        self.arm()
        self.link.send(Swipe.LEFT, 0.1, 0.15)
        self.link.disarm("Paused")
        self.executor.complete()
        self.link.update()
        self.android.swipe.assert_not_called()
        self.assertFalse(self.link.armed)

    def test_failed_monitor_does_not_rearm_on_its_own(self):
        self.arm()
        self.android.check_game.side_effect = RuntimeError("Cable disconnected")
        self.link.monitor(2.0)
        self.executor.complete()
        self.link.update()
        self.assertFalse(self.link.armed)
        self.assertEqual(self.link.status, "Cable disconnected")
        self.link.monitor(4.0)
        self.assertEqual(len(self.executor.jobs), 0)


if __name__ == "__main__":
    unittest.main()
