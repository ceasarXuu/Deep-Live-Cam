import tempfile
import types
import unittest
import os
from unittest.mock import Mock, patch

from modules.progress import (
    ProgressPlan,
    ProgressSnapshot,
    ProgressStage,
    ProgressTracker,
    TaskState,
)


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

    def test_preview_request_starts_background_worker(self):
        from modules import ui

        worker = Mock()
        worker.isRunning.return_value = False
        worker.progress_tracker.snapshot.task_id = "preview-1"
        window = types.SimpleNamespace(
            _start_worker=None,
            _preview_worker=None,
            _pending_preview_frame=None,
            _live_start_worker=None,
            _active_task_id=None,
            _last_task_kind=None,
            _last_preview_frame=0,
            btn_start=Mock(),
            btn_live=Mock(),
            _create_preview_worker=Mock(return_value=worker),
            _on_preview_frame_ready=Mock(),
            _on_preview_failed=Mock(),
            _on_preview_finished=Mock(),
            _on_progress_changed=Mock(),
        )

        with patch.object(
            ui.modules.globals, "source_path", "/tmp/source.png"
        ), patch.object(
            ui.modules.globals, "target_path", "/tmp/target.mp4"
        ):
            ui.MainWindow._begin_preview(window, 7)

        window._create_preview_worker.assert_called_once_with(7)
        self.assertIs(window._preview_worker, worker)
        self.assertEqual(window._active_task_id, "preview-1")
        self.assertEqual(window._last_preview_frame, 7)
        window.btn_start.setEnabled.assert_called_once_with(False)
        window.btn_live.setEnabled.assert_called_once_with(False)
        worker.start.assert_called_once_with()

    def test_new_preview_request_cancels_running_preview_and_queues_latest(self):
        from modules import ui

        worker = Mock()
        worker.isRunning.return_value = True
        window = types.SimpleNamespace(
            _start_worker=None,
            _preview_worker=worker,
            _pending_preview_frame=None,
        )

        with patch.object(
            ui.modules.globals, "source_path", "/tmp/source.png"
        ), patch.object(
            ui.modules.globals, "target_path", "/tmp/target.mp4"
        ):
            ui.MainWindow._begin_preview(window, 19)

        worker.cancel_token.request_cancel.assert_called_once_with()
        self.assertEqual(window._pending_preview_frame, 19)


class StartProcessingTests(unittest.TestCase):
    def test_cancelled_mapping_worker_cleans_its_task_directory(self):
        from modules import ui

        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "clip.mp4")
            tracker = ProgressTracker(
                ProgressPlan.mapping(),
                task_id="mapping-task",
            )
            tracker.cancelled("cancelled")
            task_directory = os.path.join(
                directory,
                "temp",
                "clip-mapping-task",
            )
            os.makedirs(task_directory)
            with open(
                os.path.join(task_directory, "0001.png"),
                "wb",
            ) as frame:
                frame.write(b"frame")
            worker = Mock()
            worker.progress_tracker = tracker
            window = types.SimpleNamespace(
                _map_worker=worker,
                _map_target_path=target,
                _set_file_controls_enabled=Mock(),
            )

            with patch.object(ui, "_MAPPER", None):
                ui.MainWindow._on_map_analysis_finished(window)

            self.assertFalse(os.path.exists(task_directory))
    def test_map_faces_start_uses_background_analysis_entry(self):
        from modules import ui

        window = types.SimpleNamespace(
            _begin_map_analysis=Mock(),
        )
        with patch.object(ui, "_MAPPER", None), patch.object(
            ui.modules.globals,
            "map_faces",
            True,
        ):
            ui.MainWindow._on_start(window)

        window._begin_map_analysis.assert_called_once_with()

    def test_worker_passes_progress_context_and_publishes_snapshots(self):
        from modules import ui

        received = {}
        snapshots = []

        def callback(*, progress_tracker, cancel_token):
            received["tracker"] = progress_tracker
            received["token"] = cancel_token
            progress_tracker.start_stage(
                ProgressStage.PREPARE,
                message="Preparing",
            )

        worker = ui._StartWorker(callback, ProgressPlan.image())
        worker.progressChanged.connect(snapshots.append)

        worker.run()

        self.assertIs(received["tracker"], worker.progress_tracker)
        self.assertIs(received["token"], worker.cancel_token)
        self.assertEqual(snapshots[-1].message, "Preparing")

    def test_worker_passes_frozen_request_when_provided(self):
        from modules import ui

        callback = Mock()
        request = Mock()
        worker = ui._StartWorker(
            callback,
            ProgressPlan.image(),
            request,
        )

        worker.run()

        callback.assert_called_once_with(
            progress_tracker=worker.progress_tracker,
            cancel_token=worker.cancel_token,
            task_request=request,
        )

    def test_worker_preserves_original_exception_in_failed_snapshot(self):
        from modules import ui

        snapshots = []

        def callback(**_kwargs):
            raise ValueError("decoder broke")

        worker = ui._StartWorker(callback, ProgressPlan.image())
        worker.progressChanged.connect(snapshots.append)

        with patch.object(ui.traceback, "print_exc") as print_exc:
            worker.run()

        print_exc.assert_called_once_with()
        self.assertEqual(snapshots[-1].state, TaskState.FAILED)
        self.assertEqual(snapshots[-1].error_type, "ValueError")
        self.assertEqual(snapshots[-1].error_message, "decoder broke")

    def test_start_processing_runs_callback_in_worker(self):
        from modules import ui

        callback = Mock()
        button = Mock()
        live_button = Mock()
        panel = Mock()
        worker = Mock()
        worker.isRunning.return_value = False
        worker.progress_tracker.snapshot.task_id = "task-1"
        worker_type = Mock(return_value=worker)
        request = Mock()
        window = types.SimpleNamespace(
            _start_cb=callback,
            _start_worker=None,
            _active_task_id=None,
            btn_start=button,
            btn_live=live_button,
            progress_panel=panel,
            _make_progress_plan=Mock(return_value=ProgressPlan.image()),
            _on_start_finished=Mock(),
            _on_start_failed=Mock(),
            _on_progress_changed=Mock(),
            _set_file_controls_enabled=Mock(),
            _last_file_request=None,
            _last_task_kind=None,
        )

        with patch.object(ui, "_StartWorker", worker_type):
            ui.MainWindow._begin_processing(window, request)

        worker_type.assert_called_once_with(
            callback,
            window._make_progress_plan.return_value,
            request,
        )
        window._set_file_controls_enabled.assert_called_once_with(False)
        worker.start.assert_called_once_with()
        self.assertEqual(window._active_task_id, "task-1")

    def test_main_window_ignores_snapshot_from_old_task(self):
        from modules import ui

        panel = Mock()
        window = types.SimpleNamespace(
            _active_task_id="current",
            progress_panel=panel,
        )
        stale = ProgressSnapshot(
            task_id="old",
            state=TaskState.RUNNING,
        )

        ui.MainWindow._on_progress_changed(window, stale)

        panel.render.assert_not_called()

    def test_cancel_requests_worker_token_once(self):
        from modules import ui

        worker = Mock()
        worker.cancel_token.request_cancel.return_value = True
        window = types.SimpleNamespace(
            _start_worker=worker,
        )

        ui.MainWindow._on_cancel_requested(window)

        worker.cancel_token.request_cancel.assert_called_once_with()
        worker.progress_tracker.cancelling.assert_called_once_with(
            "等待当前步骤安全停止"
        )

    def test_cancel_routes_to_preview_worker(self):
        from modules import ui

        preview_worker = Mock()
        preview_worker.cancel_token.request_cancel.return_value = True
        window = types.SimpleNamespace(
            _start_worker=None,
            _preview_worker=preview_worker,
        )

        ui.MainWindow._on_cancel_requested(window)

        preview_worker.cancel_token.request_cancel.assert_called_once_with()
        preview_worker.progress_tracker.cancelling.assert_called_once_with(
            "等待当前步骤安全停止"
        )

    def test_retry_reuses_frozen_file_request(self):
        from modules import ui

        request = Mock()
        window = types.SimpleNamespace(
            _last_task_kind="file",
            _last_live_camera_index=None,
            _last_file_request=request,
            _begin_processing=Mock(),
        )

        ui.MainWindow._on_retry_requested(window)

        window._begin_processing.assert_called_once_with(request)

    def test_open_output_uses_local_file_url(self):
        from modules import ui

        with tempfile.NamedTemporaryFile(suffix=".mp4") as output:
            with patch.object(ui.QDesktopServices, "openUrl") as open_url:
                ui.MainWindow._open_output_path(output.name)

            opened = open_url.call_args.args[0]
        self.assertTrue(opened.isLocalFile())
        self.assertEqual(opened.toLocalFile(), output.name)

    def test_finished_processing_reenables_start(self):
        from modules import ui

        button = Mock()
        live_button = Mock()
        window = types.SimpleNamespace(
            btn_start=button,
            btn_live=live_button,
            _start_worker=Mock(),
            _set_file_controls_enabled=Mock(),
        )

        ui.MainWindow._on_start_finished(window)

        window._set_file_controls_enabled.assert_called_once_with(True)
        self.assertIsNone(window._start_worker)

    def test_close_cancels_and_waits_for_running_background_worker(self):
        from modules import ui

        worker = Mock()
        worker.isRunning.return_value = True
        window = types.SimpleNamespace(
            _start_worker=worker,
            _preview_worker=None,
            _map_worker=None,
            _live_start_worker=None,
            _destroy_cb=Mock(),
        )
        event = Mock()
        with patch.object(ui, "_WEBCAM_PREVIEW", None):
            ui.MainWindow.closeEvent(window, event)

        worker.cancel_token.request_cancel.assert_called_once_with()
        worker.progress_tracker.cancelling.assert_called_once()
        worker.wait.assert_called_once_with()
        window._destroy_cb.assert_called_once_with()
        event.accept.assert_called_once_with()

    def test_file_processing_disables_live_action(self):
        from modules import ui

        callback = Mock()
        worker = Mock()
        worker.isRunning.return_value = False
        worker.progress_tracker.snapshot.task_id = "task-1"
        request = Mock()
        window = types.SimpleNamespace(
            _start_cb=callback,
            _start_worker=None,
            _active_task_id=None,
            _last_task_kind=None,
            btn_start=Mock(),
            btn_live=Mock(),
            _make_progress_plan=Mock(
                return_value=ProgressPlan.image()
            ),
            _on_start_finished=Mock(),
            _on_start_failed=Mock(),
            _on_progress_changed=Mock(),
            _set_file_controls_enabled=Mock(),
            _last_file_request=None,
        )

        with patch.object(ui, "_StartWorker", return_value=worker):
            ui.MainWindow._begin_processing(window, request)

        window._set_file_controls_enabled.assert_called_once_with(False)

    def test_live_start_is_blocked_while_file_worker_runs(self):
        from modules import ui

        file_worker = Mock()
        file_worker.isRunning.return_value = True
        window = types.SimpleNamespace(
            _start_worker=file_worker,
            _live_start_worker=None,
        )

        with patch.object(ui, "update_status") as update:
            ui.MainWindow._start_live(window, 0)

        update.assert_called_once_with(
            "File processing is already running"
        )


if __name__ == "__main__":
    unittest.main()
