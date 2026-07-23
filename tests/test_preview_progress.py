import unittest
from unittest.mock import Mock, patch

from modules.progress import (
    ProgressPlan,
    ProgressStage,
    TaskCancelled,
    TaskState,
)


class PreviewPlanTests(unittest.TestCase):
    def test_preview_plan_only_contains_real_preview_stages(self):
        plan = ProgressPlan.preview(enhancer_enabled=False)

        self.assertEqual(
            plan.stage_ids,
            (
                ProgressStage.PREPARE,
                ProgressStage.MODEL_PREPARE,
                ProgressStage.SWAP,
                ProgressStage.VERIFY,
            ),
        )


class PreviewWorkerTests(unittest.TestCase):
    def test_worker_runs_callback_with_progress_context(self):
        from modules.preview_progress import PreviewWorker

        frame = object()
        received = {}
        snapshots = []

        def process_frame(*, progress_tracker, cancel_token):
            received["tracker"] = progress_tracker
            received["token"] = cancel_token
            progress_tracker.start_stage(
                ProgressStage.PREPARE,
                message="读取预览帧",
            )
            return frame

        worker = PreviewWorker(process_frame, ProgressPlan.preview())
        worker.progressChanged.connect(snapshots.append)
        completed = Mock()
        worker.frameReady.connect(completed)

        worker.run()

        self.assertIs(received["tracker"], worker.progress_tracker)
        self.assertIs(received["token"], worker.cancel_token)
        completed.assert_called_once_with(frame)
        self.assertEqual(snapshots[-1].state, TaskState.SUCCEEDED)

    def test_worker_preserves_explicit_false_status(self):
        from modules.preview_progress import PreviewWorker

        snapshots = []
        worker = PreviewWorker(
            lambda **_kwargs: None,
            ProgressPlan.preview(),
            false_status="Unable to read target media",
        )
        worker.progressChanged.connect(snapshots.append)

        worker.run()

        self.assertEqual(snapshots[-1].state, TaskState.FAILED)
        self.assertIsNone(snapshots[-1].error_type)
        self.assertEqual(
            snapshots[-1].error_message,
            "Unable to read target media",
        )

    def test_worker_treats_cancellation_as_cancelled_not_failed(self):
        from modules.preview_progress import PreviewWorker

        snapshots = []

        def cancel(**_kwargs):
            raise TaskCancelled()

        worker = PreviewWorker(cancel, ProgressPlan.preview())
        worker.progressChanged.connect(snapshots.append)

        worker.run()

        self.assertEqual(snapshots[-1].state, TaskState.CANCELLED)
        self.assertIsNone(snapshots[-1].error_message)

    def test_worker_preserves_original_exception(self):
        from modules.preview_progress import PreviewWorker

        snapshots = []

        def fail(**_kwargs):
            raise ValueError("preview decoder broke")

        worker = PreviewWorker(fail, ProgressPlan.preview())
        worker.progressChanged.connect(snapshots.append)

        with patch("modules.preview_progress.traceback.print_exc") as print_exc:
            worker.run()

        print_exc.assert_called_once_with()
        self.assertEqual(snapshots[-1].state, TaskState.FAILED)
        self.assertEqual(snapshots[-1].error_type, "ValueError")
        self.assertEqual(
            snapshots[-1].error_message,
            "preview decoder broke",
        )


class PreviewTaskTests(unittest.TestCase):
    def test_task_reports_real_processor_stages_and_returns_frame(self):
        from modules.preview_progress import process_preview_frame
        from modules.progress import CancellationToken, ProgressTracker

        source_face = object()
        target_frame = object()
        swapped_frame = object()
        enhanced_frame = object()
        swapper = Mock(NAME="DLC.FACE-SWAPPER")
        swapper.NAME = "DLC.FACE-SWAPPER"
        swapper.process_frame.return_value = swapped_frame
        enhancer = Mock(NAME="DLC.FACE-ENHANCER-GPEN256")
        enhancer.NAME = "DLC.FACE-ENHANCER-GPEN256"
        enhancer.process_frame.return_value = enhanced_frame
        snapshots = []
        tracker = ProgressTracker(
            ProgressPlan.preview(enhancer_enabled=True),
            publish=snapshots.append,
        )

        result = process_preview_frame(
            source_path="/tmp/source.png",
            target_path="/tmp/target.mp4",
            frame_number=3,
            processors=[swapper, enhancer],
            read_target=Mock(return_value=target_frame),
            read_source=Mock(return_value=object()),
            get_source_face=Mock(return_value=source_face),
            nsfw_checker=Mock(return_value=False),
            progress_tracker=tracker,
            cancel_token=CancellationToken(),
        )

        self.assertIs(result, enhanced_frame)
        swapper.process_frame.assert_called_once_with(
            source_face,
            target_frame,
        )
        enhancer.process_frame.assert_called_once_with(
            source_face,
            swapped_frame,
        )
        self.assertIn(
            ProgressStage.SWAP,
            [snapshot.stage for snapshot in snapshots],
        )
        self.assertIn(
            ProgressStage.ENHANCE,
            [snapshot.stage for snapshot in snapshots],
        )
        self.assertEqual(snapshots[-1].stage, ProgressStage.VERIFY)

    def test_task_uses_explicit_failed_status_when_target_is_unreadable(self):
        from modules.preview_progress import process_preview_frame
        from modules.progress import CancellationToken, ProgressTracker

        tracker = ProgressTracker(ProgressPlan.preview())

        result = process_preview_frame(
            source_path="/tmp/source.png",
            target_path="/tmp/missing.mp4",
            frame_number=0,
            processors=[],
            read_target=Mock(return_value=None),
            read_source=Mock(),
            get_source_face=Mock(),
            nsfw_checker=Mock(return_value=False),
            progress_tracker=tracker,
            cancel_token=CancellationToken(),
        )

        self.assertIsNone(result)
        self.assertEqual(tracker.snapshot.state, TaskState.FAILED)
        self.assertIsNone(tracker.snapshot.error_type)
        self.assertEqual(
            tracker.snapshot.error_message,
            "Unable to read target media",
        )


if __name__ == "__main__":
    unittest.main()
