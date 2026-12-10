import unittest

from workout_controller.cadence import Chase, FramingGate, MAX_MARCH_SECONDS, Phase, PoseSample, Strides

STANDING = PoseSample(0.7, 0.7, 1.6, 1.6)
LEFT = PoseSample(0.4, 0.7, 1.4, 1.6)
RIGHT = PoseSample(0.7, 0.4, 1.6, 1.4)
BOTH = PoseSample(0.4, 0.4, 1.4, 1.4)
SMALL_LEFT = PoseSample(0.62, 0.7, 1.555, 1.6)
SMALL_RIGHT = PoseSample(0.7, 0.62, 1.6, 1.555)


class Fixture:
    def __init__(self):
        self.chase = Chase()
        self.ms = 0
        self.feed(STANDING)

    @property
    def now(self):
        return self.ms / 1000

    def feed(self, sample, seconds=0.05):
        for _ in range(round(seconds / 0.05)):
            self.ms += 50
            self.chase.frame(sample, self.now)
            self.chase.advance(self.now)

    def march(self, cycles=1, lifts=(LEFT, RIGHT), hold=0.25):
        for _ in range(cycles):
            for sample in (lifts[0], STANDING, lifts[1], STANDING):
                self.feed(sample, hold)

    def calibrate(self):
        self.chase.calibrate(self.now)
        self.feed(STANDING, 2.0)
        self.march(8)


class StrideTests(unittest.TestCase):
    def test_requires_release_and_alternation(self):
        steps = Strides(STANDING)
        self.assertFalse(steps.observe(LEFT, 0.0))
        self.assertTrue(steps.observe(LEFT, 0.05))
        self.assertFalse(steps.observe(LEFT, 0.3))
        self.assertFalse(steps.observe(STANDING, 0.4))
        self.assertFalse(steps.observe(LEFT, 0.5))
        self.assertFalse(steps.observe(RIGHT, 0.8))
        self.assertTrue(steps.observe(RIGHT, 0.85))

    def test_single_frame_spike_is_not_a_step(self):
        steps = Strides(STANDING)
        self.assertFalse(steps.observe(LEFT, 0.0))
        self.assertFalse(steps.observe(STANDING, 0.05))
        self.assertFalse(steps.observe(RIGHT, 0.1))
        self.assertFalse(steps.observe(STANDING, 0.15))
        self.assertEqual(steps.pace(0.2), 0)

    def test_knee_motion_without_foot_lift_is_not_counted(self):
        steps = Strides(STANDING)
        for i in range(10):
            lean = PoseSample(0.62, 0.7, 1.6, 1.6) if i % 2 else PoseSample(0.7, 0.62, 1.6, 1.6)
            self.assertFalse(steps.observe(lean, i * 0.3))
            self.assertFalse(steps.observe(lean, i * 0.3 + 0.06))

    def test_double_leg_motion_is_not_cadence(self):
        steps = Strides(STANDING)
        for now in range(10):
            self.assertFalse(steps.observe(BOTH, now * 2))
            self.assertFalse(steps.observe(STANDING, now * 2 + 1))
        self.assertEqual(steps.pace(20), 0)

    def test_old_steps_expire(self):
        steps = Strides(STANDING)
        self.assertFalse(steps.observe(LEFT, 0.0))
        self.assertTrue(steps.observe(LEFT, 0.05))
        self.assertGreater(steps.pace(0.5), 0)
        self.assertEqual(steps.pace(2.55), 0)


class FramingGateTests(unittest.TestCase):
    def test_waits_for_solo_player_to_step_back_and_settle(self):
        gate = FramingGate()
        gate.start(0.0)
        self.assertEqual(gate.poll(2.0, False), "waiting")
        self.assertEqual(gate.poll(3.0, True), "waiting")
        self.assertEqual(gate.poll(3.1, False), "waiting")
        self.assertEqual(gate.poll(4.0, True), "waiting")
        self.assertEqual(gate.poll(4.6, True), "ready")
        self.assertEqual(gate.poll(5.0, True), "idle")

    def test_expired_request_stays_off(self):
        gate = FramingGate()
        gate.start(0.0)
        self.assertEqual(gate.poll(12.0, False), "expired")
        self.assertEqual(gate.poll(13.0, True), "idle")


class ChaseTests(unittest.TestCase):
    def test_calibration_needs_movement(self):
        rig = Fixture()
        rig.chase.calibrate(rig.now)
        rig.feed(STANDING, 2.0 + MAX_MARCH_SECONDS)
        self.assertEqual(rig.chase.phase, Phase.READY)
        self.assertIn("Not enough", rig.chase.message)

    def test_small_foot_lifts_calibrate_without_high_knees(self):
        rig = Fixture()
        rig.chase.calibrate(rig.now)
        rig.feed(STANDING, 2.0)
        rig.march(8, (SMALL_LEFT, SMALL_RIGHT))
        self.assertEqual(rig.chase.phase, Phase.LIVE)
        self.assertAlmostEqual(rig.chase.target_pace, 96.0)

    def test_slow_start_gets_more_time_and_uses_actual_rhythm(self):
        rig = Fixture()
        rig.chase.calibrate(rig.now)
        rig.feed(STANDING, 2.0 + 8.0)
        self.assertEqual(rig.chase.phase, Phase.MARCH)
        rig.march(4, (SMALL_LEFT, SMALL_RIGHT), hold=0.5)
        self.assertEqual(rig.chase.phase, Phase.LIVE)
        self.assertAlmostEqual(rig.chase.target_pace, 48.0)

    def test_one_side_repeatedly_does_not_finish_calibration(self):
        rig = Fixture()
        rig.chase.calibrate(rig.now)
        rig.feed(STANDING, 2.0)
        rig.march(8, (SMALL_LEFT, SMALL_LEFT))
        self.assertEqual(rig.chase.calibration_steps, 1)
        self.assertEqual(rig.chase.phase, Phase.MARCH)

    def test_three_march_stop_resume_trials(self):
        rig = Fixture()
        rig.calibrate()
        self.assertEqual(rig.chase.phase, Phase.LIVE)
        self.assertAlmostEqual(rig.chase.target_pace, 96.0)
        for _ in range(3):
            rig.march(3)
            before = rig.chase.meter
            rig.feed(STANDING, 0.5)
            self.assertEqual(rig.chase.meter, before)
            rig.feed(STANDING, 3.5)
            self.assertLess(rig.chase.meter, before)
            self.assertGreater(rig.chase.meter, 0)
            after_stop = rig.chase.meter
            rig.march(4)
            self.assertGreater(rig.chase.meter, after_stop)

    def test_lost_tracking_freezes_and_needs_explicit_resume(self):
        rig = Fixture()
        rig.calibrate()
        rig.feed(STANDING, 4)
        meter = rig.chase.meter
        rig.feed(None, 0.5)
        self.assertEqual(rig.chase.phase, Phase.LIVE)
        self.assertEqual(rig.chase.meter, meter)
        rig.feed(None, 1.0)
        self.assertEqual(rig.chase.phase, Phase.PAUSED)
        rig.chase.toggle(rig.now)
        self.assertEqual(rig.chase.phase, Phase.PAUSED)
        rig.march(2)
        self.assertEqual(rig.chase.phase, Phase.PAUSED)
        self.assertEqual(rig.chase.meter, meter)
        rig.chase.toggle(rig.now)
        self.assertEqual(rig.chase.phase, Phase.LIVE)
        self.assertEqual(rig.chase.current_pace, 0)

    def test_stalled_camera_requires_resume_even_after_new_frame(self):
        rig = Fixture()
        rig.calibrate()
        rig.ms += 1500
        rig.feed(STANDING)
        self.assertEqual(rig.chase.phase, Phase.PAUSED)

    def test_caught_stays_ended_until_restart(self):
        rig = Fixture()
        rig.calibrate()
        rig.feed(STANDING, 10.0)
        self.assertEqual(rig.chase.phase, Phase.CAUGHT)
        self.assertEqual(rig.chase.meter, 0)
        rig.march(4)
        self.assertEqual(rig.chase.meter, 0)
        rig.chase.toggle(rig.now)
        self.assertEqual(rig.chase.phase, Phase.LIVE)
        self.assertEqual(rig.chase.meter, 100)


if __name__ == "__main__":
    unittest.main()
