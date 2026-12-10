import importlib.util
import unittest
from unittest.mock import Mock, patch


@unittest.skipUnless(
    all(importlib.util.find_spec(name) for name in ("cv2", "mediapipe", "numpy")),
    "webcam dependencies are not installed",
)
class PreviewTests(unittest.TestCase):
    def test_requests_hd_first_and_releases_a_failed_mode_before_fallback(self):
        from workout_controller import __main__ as app

        rejected = Mock()
        rejected.read.return_value = (False, None)
        accepted = Mock()
        accepted.read.return_value = (True, object())
        with patch.object(app.cv2, "VideoCapture", side_effect=[rejected, accepted]):
            self.assertIs(app.open_camera(0, app.DEFAULT_RESOLUTION), accepted)
        rejected.set.assert_any_call(app.cv2.CAP_PROP_FRAME_WIDTH, 1280)
        rejected.set.assert_any_call(app.cv2.CAP_PROP_FRAME_HEIGHT, 720)
        rejected.release.assert_called_once()
        accepted.set.assert_any_call(app.cv2.CAP_PROP_FRAME_WIDTH, 640)
        accepted.set.assert_any_call(app.cv2.CAP_PROP_FRAME_HEIGHT, 480)
        accepted.release.assert_not_called()

    def test_hud_fits_common_webcam_sizes_without_cropping_the_body(self):
        import numpy as np
        from workout_controller import __main__ as app

        for width, height in ((1280, 720), (640, 480)):
            with self.subTest(width=width, height=height):
                frame = np.full((height, width, 3), 100, dtype=np.uint8)
                canvas = app.hud(frame, app.Chase(), 0)
                self.assertGreaterEqual(canvas.shape[1], 800)
                self.assertLessEqual(canvas.shape[0], 741)
                self.assertEqual(canvas[151, canvas.shape[1] // 2, 0], 100)
                self.assertEqual(canvas[-51, canvas.shape[1] // 2, 0], 100)


if __name__ == "__main__":
    unittest.main()
