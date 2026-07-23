import unittest


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class ProgressPlanTests(unittest.TestCase):
    def test_stage_weights_are_normalized_after_disabled_stage_is_removed(self):
        from modules.progress import ProgressPlan, ProgressStage

        plan = ProgressPlan.image(enhancer_enabled=False)

        self.assertAlmostEqual(sum(stage.weight for stage in plan.stages), 1.0)
        self.assertNotIn(ProgressStage.ENHANCE, plan.stage_ids)

    def test_overall_fraction_combines_completed_and_current_stage(self):
        from modules.progress import ProgressPlan, ProgressStage

        plan = ProgressPlan.image(enhancer_enabled=True)
        prepare_weight = plan.weight_for(ProgressStage.PREPARE)
        swap_weight = plan.weight_for(ProgressStage.SWAP)

        fraction = plan.overall_fraction(
            current=ProgressStage.SWAP,
            current_fraction=0.5,
        )

        self.assertAlmostEqual(
            fraction,
            prepare_weight + swap_weight * 0.5,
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
            plan.weight_for(ProgressStage.PREPARE),
        )


class ProgressTrackerTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
