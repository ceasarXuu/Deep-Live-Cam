import unittest
from unittest.mock import patch

from modules.progress import (
    CancellationToken,
    ProgressPlan,
    ProgressTracker,
    TaskCancelled,
)


class DiskVideoProgressTests(unittest.TestCase):
    def test_process_video_propagates_explicit_frame_failure(self):
        from modules.processors.frame import core

        def process_frames(_source, _paths, _progress):
            return False

        with patch.object(core.modules.globals, "execution_threads", 1):
            result = core.process_video(
                "source.png",
                ["1.png"],
                process_frames,
            )

        self.assertIs(result, False)

    def test_process_video_reports_each_completed_frame(self):
        from modules.processors.frame import core

        snapshots = []
        tracker = ProgressTracker(
            ProgressPlan.video(
                enhancer_enabled=False,
                audio_enabled=False,
            ),
            publish=snapshots.append,
        )

        def process_frames(_source, paths, progress):
            progress.update(len(paths))

        with patch.object(core.modules.globals, "execution_threads", 1):
            core.process_video(
                "source.png",
                ["1.png", "2.png", "3.png"],
                process_frames,
                progress_tracker=tracker,
                cancel_token=CancellationToken(),
            )

        self.assertEqual(tracker.snapshot.completed, 3)
        self.assertEqual(tracker.snapshot.total, 3)
        self.assertEqual(tracker.snapshot.stage_fraction, 1.0)
        self.assertTrue(
            any(snapshot.completed == 1 for snapshot in snapshots)
        )

    def test_process_video_checks_cancel_before_next_frame(self):
        from modules.processors.frame import core

        calls = []
        token = CancellationToken()
        tracker = ProgressTracker(
            ProgressPlan.video(
                enhancer_enabled=False,
                audio_enabled=False,
            )
        )

        def process_frames(_source, paths, progress):
            calls.extend(paths)
            progress.update(len(paths))
            token.request_cancel()

        with patch.object(core.modules.globals, "execution_threads", 1):
            with self.assertRaises(TaskCancelled):
                core.process_video(
                    "source.png",
                    ["1.png", "2.png", "3.png"],
                    process_frames,
                    progress_tracker=tracker,
                    cancel_token=token,
                )

        self.assertEqual(calls, ["1.png"])


if __name__ == "__main__":
    unittest.main()
