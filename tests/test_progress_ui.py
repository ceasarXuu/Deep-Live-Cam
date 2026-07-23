import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from modules.progress import ProgressSnapshot, ProgressStage, TaskState


class ProgressPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from modules.progress_ui import ProgressPanel

        self.panel = ProgressPanel()
        self.panel.show()
        self.app.processEvents()

    def tearDown(self):
        self.panel.close()

    def test_running_snapshot_renders_fraction_and_cancel(self):
        snapshot = ProgressSnapshot(
            task_id="task-1",
            state=TaskState.RUNNING,
            stage=ProgressStage.SWAP,
            stage_fraction=0.5,
            overall_fraction=0.42,
            completed=126,
            total=300,
            unit="frame",
            elapsed_seconds=15,
            units_per_second=8.4,
            eta_seconds=21,
            message="Processing faces",
        )

        self.panel.render(snapshot)

        self.assertEqual(self.panel.progress_bar.value(), 42)
        self.assertTrue(self.panel.cancel_button.isEnabled())
        self.assertIn("126 / 300", self.panel.metrics_label.text())
        self.assertIn("8.4", self.panel.metrics_label.text())

    def test_indeterminate_stage_uses_busy_progress_bar(self):
        snapshot = ProgressSnapshot(
            task_id="task-1",
            state=TaskState.PREPARING,
            stage=ProgressStage.MODEL_PREPARE,
            stage_fraction=None,
            overall_fraction=0.15,
            message="Preparing CoreML",
        )

        self.panel.render(snapshot)

        self.assertEqual(self.panel.progress_bar.minimum(), 0)
        self.assertEqual(self.panel.progress_bar.maximum(), 0)
        self.assertIn("CoreML", self.panel.stage_label.text())

    def test_details_button_expands_recent_status(self):
        snapshot = ProgressSnapshot(
            task_id="task-1",
            state=TaskState.RUNNING,
            stage=ProgressStage.SWAP,
            stage_fraction=0.1,
            overall_fraction=0.2,
            message="Frame 1",
        )
        self.panel.render(snapshot)
        self.assertTrue(self.panel.details_widget.isHidden())

        self.panel.details_button.click()

        self.assertFalse(self.panel.details_widget.isHidden())
        self.assertEqual(self.panel.recent_status.count(), 1)
        self.assertIn("Frame 1", self.panel.recent_status.item(0).text())

    def test_cancelling_snapshot_disables_cancel_button(self):
        snapshot = ProgressSnapshot(
            task_id="task-1",
            state=TaskState.CANCELLING,
            stage=ProgressStage.SWAP,
            overall_fraction=0.4,
        )

        self.panel.render(snapshot)

        self.assertFalse(self.panel.cancel_button.isEnabled())
        self.assertIn("取消", self.panel.cancel_button.text())

    def test_success_card_exposes_output_actions(self):
        with tempfile.NamedTemporaryFile(suffix=".mp4") as output:
            snapshot = ProgressSnapshot(
                task_id="task-1",
                state=TaskState.SUCCEEDED,
                stage=ProgressStage.VERIFY,
                stage_fraction=1.0,
                overall_fraction=1.0,
                elapsed_seconds=12.5,
                output_path=output.name,
            )

            self.panel.render(snapshot)

            self.assertFalse(self.panel.open_file_button.isHidden())
            self.assertFalse(self.panel.open_directory_button.isHidden())
            self.assertTrue(self.panel.open_file_button.isEnabled())
            self.assertTrue(self.panel.cancel_button.isHidden())

    def test_success_card_hides_actions_for_missing_output(self):
        snapshot = ProgressSnapshot(
            task_id="task-1",
            state=TaskState.SUCCEEDED,
            output_path="/missing/output.mp4",
        )

        self.panel.render(snapshot)

        self.assertTrue(self.panel.open_file_button.isHidden())
        self.assertTrue(self.panel.open_directory_button.isHidden())

    def test_failure_shows_original_exception_details_and_retry(self):
        snapshot = ProgressSnapshot(
            task_id="task-1",
            state=TaskState.FAILED,
            stage=ProgressStage.ENHANCE,
            overall_fraction=0.7,
            error_type="FileNotFoundError",
            error_message="model.onnx",
        )

        self.panel.render(snapshot)

        self.assertIn("FileNotFoundError", self.panel.stage_label.text())
        self.assertIn("model.onnx", self.panel.stage_label.text())
        self.assertFalse(self.panel.retry_button.isHidden())

    def test_live_state_hides_percentage_progress(self):
        snapshot = ProgressSnapshot(
            task_id="live-1",
            state=TaskState.LIVE,
            stage=ProgressStage.LIVE_RUNNING,
            fps=24.8,
            frame_time_ms=40,
            dropped_frames=3,
        )

        self.panel.render(snapshot)

        self.assertTrue(self.panel.progress_bar.isHidden())
        self.assertTrue(self.panel.cancel_button.isHidden())
        self.assertIn("24.8 FPS", self.panel.metrics_label.text())
        self.assertIn("40.0 ms", self.panel.metrics_label.text())
        self.assertIn("丢帧 3", self.panel.metrics_label.text())

    def test_limited_live_performance_sets_warning_property(self):
        snapshot = ProgressSnapshot(
            task_id="live-1",
            state=TaskState.LIVE,
            stage=ProgressStage.LIVE_RUNNING,
            fps=8.0,
            frame_time_ms=125,
            performance_limited=True,
        )

        self.panel.render(snapshot)

        self.assertTrue(self.panel.property("performanceLimited"))


if __name__ == "__main__":
    unittest.main()
