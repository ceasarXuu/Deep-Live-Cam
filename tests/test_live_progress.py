import types
import unittest
from unittest.mock import Mock

from modules.progress import (
    ProgressPlan,
    ProgressStage,
    ProgressTracker,
    TaskState,
)


class LiveProgressReporterTests(unittest.TestCase):
    def setUp(self):
        from modules.live_progress import LiveProgressReporter

        self.snapshots = []
        self.tracker = ProgressTracker(
            ProgressPlan.live(),
            publish=self.snapshots.append,
        )
        self.reporter = LiveProgressReporter(self.tracker)

    def test_startup_transitions_to_unbounded_live_metrics(self):
        self.reporter.opening_camera()
        self.reporter.preparing_models()
        self.reporter.waiting_for_first_frame()
        self.reporter.frame_processed(fps=24.8, frame_time_ms=40)

        stages = [snapshot.stage for snapshot in self.snapshots]
        self.assertIn(ProgressStage.LIVE_START, stages)
        self.assertIn(ProgressStage.MODEL_PREPARE, stages)
        self.assertIn(ProgressStage.FIRST_FRAME, stages)
        self.assertEqual(self.tracker.snapshot.state, TaskState.LIVE)
        self.assertEqual(self.tracker.snapshot.fps, 24.8)
        self.assertEqual(self.tracker.snapshot.frame_time_ms, 40)

    def test_dropped_frames_and_performance_limit_are_structured(self):
        self.reporter.frame_dropped(3)
        self.reporter.frame_processed(
            fps=8,
            frame_time_ms=125,
            target_fps=30,
        )

        self.assertEqual(self.tracker.snapshot.dropped_frames, 3)
        self.assertTrue(self.tracker.snapshot.performance_limited)

    def test_stop_returns_tracker_to_idle(self):
        self.reporter.frame_processed(fps=30, frame_time_ms=33)

        self.reporter.stopped()

        self.assertEqual(self.tracker.snapshot.state, TaskState.IDLE)
        self.assertIsNone(self.tracker.snapshot.stage)


class LiveStartupWorkerTests(unittest.TestCase):
    def test_cancelled_startup_releases_camera_and_is_not_failed(self):
        from modules.live_progress import LiveStartupWorker

        reporter = Mock()
        reporter.tracker = ProgressTracker(ProgressPlan.live())
        capture = Mock()
        capture.start.return_value = True
        worker = LiveStartupWorker(
            camera_index=0,
            reporter=reporter,
            prepare_models=Mock(return_value=True),
            capture_factory=Mock(return_value=capture),
        )
        worker.cancel_token.request_cancel()
        cancelled = Mock()
        worker.cancelled.connect(cancelled)

        worker.run()

        self.assertEqual(
            reporter.tracker.snapshot.state,
            TaskState.CANCELLED,
        )
        cancelled.assert_called_once_with()
    def test_worker_opens_camera_then_prepares_models(self):
        from modules.live_progress import LiveStartupWorker

        reporter = Mock()
        capture = Mock()
        capture.start.return_value = True
        ready = []
        worker = LiveStartupWorker(
            camera_index=2,
            reporter=reporter,
            prepare_models=Mock(),
            capture_factory=Mock(return_value=capture),
        )
        worker.ready.connect(ready.append)

        worker.run()

        reporter.opening_camera.assert_called_once_with()
        reporter.preparing_models.assert_called_once_with()
        reporter.waiting_for_first_frame.assert_called_once_with()
        self.assertEqual(ready, [capture])

    def test_camera_failure_uses_existing_status_without_exception_type(self):
        from modules.live_progress import LiveStartupWorker

        reporter = Mock()
        capture = Mock()
        capture.start.return_value = False
        worker = LiveStartupWorker(
            camera_index=0,
            reporter=reporter,
            prepare_models=Mock(),
            capture_factory=Mock(return_value=capture),
        )

        worker.run()

        reporter.failed_status.assert_called_once_with(
            "Failed to start camera"
        )

    def test_model_prepare_false_uses_explicit_failure_status(self):
        from modules.live_progress import LiveStartupWorker

        reporter = Mock()
        capture = Mock()
        capture.start.return_value = True
        worker = LiveStartupWorker(
            camera_index=0,
            reporter=reporter,
            prepare_models=Mock(return_value=False),
            capture_factory=Mock(return_value=capture),
        )

        worker.run()

        reporter.failed_status.assert_called_once_with(
            "Failed to prepare live models"
        )
        capture.release.assert_called_once_with()


class WebcamProgressIntegrationTests(unittest.TestCase):
    def test_close_stops_live_reporter(self):
        from modules import ui

        event = Mock()
        reporter = Mock()
        window = types.SimpleNamespace(
            _stop_event=Mock(),
            _timer=Mock(),
            _capture_worker=Mock(),
            _processing_worker=Mock(),
            _cap=Mock(),
            _progress_reporter=reporter,
        )

        ui.WebcamPreviewWindow.closeEvent(window, event)

        reporter.stopped.assert_called_once_with()
        event.accept.assert_called_once_with()

    def test_retry_uses_last_live_camera_instead_of_file_worker(self):
        from modules import ui

        window = types.SimpleNamespace(
            _last_task_kind="live",
            _last_live_camera_index=2,
            _start_live=Mock(),
            _begin_processing=Mock(),
        )

        ui.MainWindow._on_retry_requested(window)

        window._start_live.assert_called_once_with(2)
        window._begin_processing.assert_not_called()


if __name__ == "__main__":
    unittest.main()
