import unittest
from concurrent.futures import ThreadPoolExecutor

from modules.progress import (
    ProgressPlan,
    ProgressStage,
    ProgressTracker,
    TaskState,
)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class ProgressPlanTests(unittest.TestCase):
    def test_file_plans_include_indeterminate_model_prepare_stage(self):
        from modules.progress import ProgressPlan, ProgressStage

        for plan in (
            ProgressPlan.image(),
            ProgressPlan.video(),
        ):
            self.assertIn(
                ProgressStage.MODEL_PREPARE,
                plan.stage_ids,
            )

    def test_stage_weights_are_normalized_after_disabled_stage_is_removed(self):
        from modules.progress import ProgressPlan, ProgressStage

        plan = ProgressPlan.image(enhancer_enabled=False)

        self.assertAlmostEqual(sum(stage.weight for stage in plan.stages), 1.0)
        self.assertNotIn(ProgressStage.ENHANCE, plan.stage_ids)

    def test_overall_fraction_combines_completed_and_current_stage(self):
        from modules.progress import ProgressPlan, ProgressStage

        plan = ProgressPlan.image(enhancer_enabled=True)
        prepare_weight = plan.weight_for(ProgressStage.PREPARE)
        model_weight = plan.weight_for(ProgressStage.MODEL_PREPARE)
        swap_weight = plan.weight_for(ProgressStage.SWAP)

        fraction = plan.overall_fraction(
            current=ProgressStage.SWAP,
            current_fraction=0.5,
        )

        self.assertAlmostEqual(
            fraction,
            prepare_weight + model_weight + swap_weight * 0.5,
        )

    def test_indeterminate_stage_stays_at_stage_entry_fraction(self):
        from modules.progress import ProgressPlan, ProgressStage

        plan = ProgressPlan.video(enhancer_enabled=True)

        fraction = plan.overall_fraction(
            current=ProgressStage.SWAP,
            current_fraction=None,
        )

        self.assertAlmostEqual(
            fraction,
            plan.weight_for(ProgressStage.PREPARE)
            + plan.weight_for(ProgressStage.MODEL_PREPARE),
        )


class ProgressTrackerTests(unittest.TestCase):
    def test_terminal_state_rejects_late_success_and_stage_updates(self):
        tracker = ProgressTracker(ProgressPlan.image(False))
        tracker.start_stage(ProgressStage.PREPARE)
        tracker.cancelled("cancelled")

        tracker.succeeded(message="late success")
        tracker.start_stage(ProgressStage.SWAP)

        self.assertEqual(tracker.snapshot.state, TaskState.CANCELLED)
        self.assertEqual(tracker.snapshot.message, "cancelled")

    def test_cancelling_state_cannot_return_to_running(self):
        tracker = ProgressTracker(ProgressPlan.video(False, False))
        tracker.start_stage(ProgressStage.SWAP)
        tracker.cancelling("stopping")

        tracker.start_stage(ProgressStage.ENCODE)

        self.assertEqual(tracker.snapshot.state, TaskState.CANCELLING)
        self.assertEqual(tracker.snapshot.stage, ProgressStage.SWAP)

    def test_cancelling_state_cannot_become_succeeded(self):
        tracker = ProgressTracker(ProgressPlan.image(False))
        tracker.start_stage(ProgressStage.SWAP)
        tracker.cancelling("stopping")

        tracker.succeeded(message="late success")

        self.assertEqual(tracker.snapshot.state, TaskState.CANCELLING)
        self.assertEqual(tracker.snapshot.message, "stopping")

    def test_live_stop_rejects_late_frame_metric(self):
        tracker = ProgressTracker(ProgressPlan.live())
        tracker.live(
            fps=10,
            frame_time_ms=100,
            dropped_frames=0,
            performance_limited=False,
        )
        tracker.idle("stopped")

        tracker.live(
            fps=12,
            frame_time_ms=80,
            dropped_frames=1,
            performance_limited=False,
        )

        self.assertEqual(tracker.snapshot.state, TaskState.IDLE)
        self.assertEqual(tracker.snapshot.message, "stopped")

    def test_auxiliary_download_reports_bytes_without_changing_overall(self):
        from modules.progress import (
            ProgressPlan,
            ProgressStage,
            ProgressTracker,
        )

        tracker = ProgressTracker(ProgressPlan.image())

        tracker.start_auxiliary_stage(
            ProgressStage.MODEL_DOWNLOAD,
            total=100,
            unit="B",
        )
        tracker.update(25)

        self.assertEqual(tracker.snapshot.stage_fraction, 0.25)
        self.assertEqual(tracker.snapshot.overall_fraction, 0.0)

    def test_progress_never_moves_backwards_within_a_stage(self):
        from modules.progress import ProgressPlan, ProgressStage, ProgressTracker

        clock = FakeClock()
        tracker = ProgressTracker(ProgressPlan.video(), clock=clock)
        tracker.start_stage(ProgressStage.SWAP, total=100, unit="frame")
        tracker.update(40)
        tracker.update(20)

        self.assertEqual(tracker.snapshot.completed, 40)
        self.assertAlmostEqual(tracker.snapshot.stage_fraction, 0.4)

    def test_eta_appears_after_ten_completed_units(self):
        from modules.progress import ProgressPlan, ProgressStage, ProgressTracker

        clock = FakeClock()
        tracker = ProgressTracker(ProgressPlan.video(), clock=clock)
        tracker.start_stage(ProgressStage.SWAP, total=100, unit="frame")
        clock.advance(1)
        tracker.update(9)
        self.assertIsNone(tracker.snapshot.eta_seconds)

        tracker.update(10)

        self.assertAlmostEqual(tracker.snapshot.units_per_second, 10.0)
        self.assertAlmostEqual(tracker.snapshot.eta_seconds, 9.0)

    def test_eta_appears_after_two_seconds(self):
        from modules.progress import ProgressPlan, ProgressStage, ProgressTracker

        clock = FakeClock()
        tracker = ProgressTracker(ProgressPlan.video(), clock=clock)
        tracker.start_stage(ProgressStage.SWAP, total=10, unit="frame")
        clock.advance(2)
        tracker.update(2)

        self.assertAlmostEqual(tracker.snapshot.units_per_second, 1.0)
        self.assertAlmostEqual(tracker.snapshot.eta_seconds, 8.0)

    def test_stage_change_resets_speed_and_eta(self):
        from modules.progress import ProgressPlan, ProgressStage, ProgressTracker

        clock = FakeClock()
        tracker = ProgressTracker(ProgressPlan.video(), clock=clock)
        tracker.start_stage(ProgressStage.SWAP, total=10, unit="frame")
        clock.advance(2)
        tracker.update(2)
        self.assertIsNotNone(tracker.snapshot.eta_seconds)

        tracker.start_stage(ProgressStage.ENCODE, total=10, unit="second")

        self.assertIsNone(tracker.snapshot.units_per_second)
        self.assertIsNone(tracker.snapshot.eta_seconds)

    def test_failure_preserves_original_exception_details(self):
        from modules.progress import ProgressPlan, ProgressStage, ProgressTracker

        tracker = ProgressTracker(ProgressPlan.image())
        tracker.start_stage(ProgressStage.SWAP)
        error = FileNotFoundError("model.onnx")

        tracker.failed(error)

        self.assertEqual(tracker.snapshot.error_type, "FileNotFoundError")
        self.assertEqual(tracker.snapshot.error_message, "model.onnx")

    def test_task_identity_is_stable_across_snapshots(self):
        from modules.progress import ProgressPlan, ProgressStage, ProgressTracker

        tracker = ProgressTracker(ProgressPlan.image(), task_id="task-123")
        first = tracker.snapshot
        tracker.start_stage(ProgressStage.PREPARE)
        second = tracker.snapshot

        self.assertEqual(first.task_id, "task-123")
        self.assertEqual(second.task_id, "task-123")


class CancellationTests(unittest.TestCase):
    def test_cancel_request_is_idempotent(self):
        from modules.progress import CancellationToken

        token = CancellationToken()

        self.assertTrue(token.request_cancel())
        self.assertFalse(token.request_cancel())
        self.assertTrue(token.is_cancelled)

    def test_only_one_concurrent_cancel_request_wins(self):
        from modules.progress import CancellationToken

        token = CancellationToken()
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _index: token.request_cancel(), range(20)))

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 19)

    def test_raise_if_cancelled_uses_control_flow_exception(self):
        from modules.progress import CancellationToken, TaskCancelled

        token = CancellationToken()
        token.request_cancel()

        with self.assertRaises(TaskCancelled):
            token.raise_if_cancelled()

    def test_cancelled_tracker_does_not_report_failure(self):
        from modules.progress import (
            ProgressPlan,
            ProgressStage,
            ProgressTracker,
            TaskState,
        )

        tracker = ProgressTracker(ProgressPlan.video())
        tracker.start_stage(ProgressStage.SWAP, total=100, unit="frame")

        tracker.cancelling()
        self.assertEqual(tracker.snapshot.state, TaskState.CANCELLING)
        tracker.cancelled()

        self.assertEqual(tracker.snapshot.state, TaskState.CANCELLED)
        self.assertIsNone(tracker.snapshot.error_type)
        self.assertIsNone(tracker.snapshot.error_message)
        self.assertIsNone(tracker.snapshot.eta_seconds)


if __name__ == "__main__":
    unittest.main()
