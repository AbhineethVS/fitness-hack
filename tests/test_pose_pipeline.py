from contextlib import nullcontext
from queue import Queue
from threading import Event
import unittest
from unittest.mock import Mock

from workout_controller.pose_pipeline import PosePipeline


class PosePipelineTests(unittest.TestCase):
    def test_slow_inference_skips_old_camera_frames(self):
        queued = Queue()
        queued.put((True, "first"))
        inferred_first = Event()
        capture_drained = Event()
        finish_first = Event()
        reads = 0

        def read():
            nonlocal reads
            reads += 1
            if reads == 4:
                capture_drained.set()
            return queued.get(timeout=2)

        def infer(_detector, frame):
            if frame.sequence == 1:
                inferred_first.set()
                if not finish_first.wait(2):
                    raise RuntimeError("test timed out waiting to finish inference")
            return frame.image.upper()

        camera = Mock()
        camera.read.side_effect = read
        infer = Mock(side_effect=infer)
        with PosePipeline(camera, nullcontext, infer) as pipeline:
            try:
                self.assertTrue(inferred_first.wait(2))
                queued.put((True, "skip"))
                queued.put((True, "latest"))
                self.assertTrue(capture_drained.wait(2))
                finish_first.set()
                result = pipeline.latest(1, timeout=2)
                self.assertEqual((result.frame.sequence, result.frame.image, result.pose), (3, "latest", "LATEST"))
                self.assertGreaterEqual(result.ready, result.frame.captured)
                self.assertEqual([call.args[1].sequence for call in infer.call_args_list], [1, 3])
                self.assertIsNone(pipeline.latest(3))
            finally:
                finish_first.set()
                queued.put((False, None))
        camera.release.assert_called_once()

    def test_camera_failure_surfaces_without_waiting_for_more_pose_results(self):
        camera = Mock()
        camera.read.return_value = (False, None)
        with PosePipeline(camera, nullcontext, Mock()) as pipeline:
            with self.assertRaisesRegex(RuntimeError, "Camera read failed"):
                pipeline.latest(0, timeout=2)
        camera.release.assert_called_once()


if __name__ == "__main__":
    unittest.main()
