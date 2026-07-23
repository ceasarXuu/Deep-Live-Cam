import types
import unittest
from unittest.mock import Mock, patch


class StatusUpdateTests(unittest.TestCase):
    def test_status_update_does_not_reenter_the_ui_event_loop(self):
        from modules import ui

        current_thread = object()
        app = Mock()
        app.thread.return_value = current_thread
        fake_qthread = types.SimpleNamespace(
            currentThread=Mock(return_value=current_thread)
        )

        with patch.object(ui, "_APP", app), patch.object(
            ui, "QThread", fake_qthread
        ), patch.object(ui, "_emit_status"):
            ui.update_status("Loading model")

        app.processEvents.assert_not_called()


class PreviewFrameTests(unittest.TestCase):
    def test_image_preview_uses_image_reader(self):
        from modules import ui

        frame = object()
        with patch.object(ui, "is_image", return_value=True), patch.object(
            ui, "is_video", return_value=False
        ), patch.object(
            ui, "imread_unicode", return_value=frame
        ) as read_image, patch.object(
            ui, "get_video_frame", side_effect=AssertionError("video reader used")
        ):
            result = ui._read_preview_frame("/tmp/target.png", 0)

        self.assertIs(result, frame)
        read_image.assert_called_once_with("/tmp/target.png")

    def test_video_preview_uses_requested_frame(self):
        from modules import ui

        frame = object()
        with patch.object(ui, "is_image", return_value=False), patch.object(
            ui, "is_video", return_value=True
        ), patch.object(ui, "get_video_frame", return_value=frame) as read_video:
            result = ui._read_preview_frame("/tmp/target.mp4", 12)

        self.assertIs(result, frame)
        read_video.assert_called_once_with("/tmp/target.mp4", 12)


class StartProcessingTests(unittest.TestCase):
    def test_start_processing_runs_callback_in_worker(self):
        from modules import ui

        callback = Mock()
        button = Mock()
        worker = Mock()
        worker.isRunning.return_value = False
        worker_type = Mock(return_value=worker)
        window = types.SimpleNamespace(
            _start_cb=callback,
            _start_worker=None,
            btn_start=button,
            _on_start_finished=Mock(),
            _on_start_failed=Mock(),
        )

        with patch.object(ui, "_StartWorker", worker_type):
            ui.MainWindow._begin_processing(window)

        worker_type.assert_called_once_with(callback)
        button.setEnabled.assert_called_once_with(False)
        worker.start.assert_called_once_with()

    def test_finished_processing_reenables_start(self):
        from modules import ui

        button = Mock()
        window = types.SimpleNamespace(btn_start=button, _start_worker=Mock())

        ui.MainWindow._on_start_finished(window)

        button.setEnabled.assert_called_once_with(True)
        self.assertIsNone(window._start_worker)


if __name__ == "__main__":
    unittest.main()
