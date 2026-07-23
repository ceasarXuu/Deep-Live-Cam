import os
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from modules.progress import ProgressPlan, ProgressTracker


class MappedAssetLifecycleTests(unittest.TestCase):
    def _mapped_request(self, directory, frame_path, keep_frames=False):
        from modules import core
        from modules.task_request import FileTaskRequest

        with patch.multiple(
            core.modules.globals,
            source_path="/tmp/source.png",
            target_path=os.path.join(directory, "clip.mp4"),
            output_path=os.path.join(directory, "output.mp4"),
            frame_processors=["face_swapper"],
            map_faces=True,
            keep_frames=keep_frames,
            source_target_map=[
                {
                    "source": {"face": object()},
                    "target_faces_in_frame": [
                        {"location": frame_path, "faces": [object()]}
                    ],
                }
            ],
        ):
            return FileTaskRequest.capture()

    def test_working_copy_preserves_original_mapping_bytes(self):
        from modules import mapped_assets

        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "clip.mp4")
            mapping_directory = os.path.join(
                directory,
                "temp",
                "clip-mapping-task",
            )
            os.makedirs(mapping_directory)
            original = os.path.join(mapping_directory, "0001.png")
            with open(original, "wb") as frame:
                frame.write(b"original")

            copies = mapped_assets.copy_mapped_frames_for_task(
                [original],
                target,
                "file-task",
            )
            working = copies[original]
            with open(working, "wb") as frame:
                frame.write(b"processed")

            with open(original, "rb") as frame:
                self.assertEqual(frame.read(), b"original")
            self.assertEqual(
                os.path.dirname(working),
                os.path.join(directory, "temp", "clip-file-task"),
            )

    def test_failed_task_discards_working_copy_but_keeps_original(self):
        from modules.file_task import FileTaskContext
        from modules.mapped_assets import prepare_active_mapped_frames

        with tempfile.TemporaryDirectory() as directory:
            mapping_directory = os.path.join(
                directory,
                "temp",
                "clip-mapping-task",
            )
            os.makedirs(mapping_directory)
            original = os.path.join(mapping_directory, "0001.png")
            with open(original, "wb") as frame:
                frame.write(b"original")
            request = self._mapped_request(directory, original)
            tracker = ProgressTracker(
                ProgressPlan.video(False, False),
                task_id="file-task",
            )
            context = FileTaskContext.create(
                request=request,
                tracker=tracker,
                cancel_token=None,
            )

            def fail(active_tracker, _token, _staged):
                working = prepare_active_mapped_frames(
                    request,
                    active_tracker.snapshot.task_id,
                )[0]
                with open(working, "wb") as frame:
                    frame.write(b"processed")
                active_tracker.failed_status("encoding failed")

            context.execute(fail)

            with open(original, "rb") as frame:
                self.assertEqual(frame.read(), b"original")
            self.assertFalse(
                os.path.exists(
                    os.path.join(directory, "temp", "clip-file-task")
                )
            )

    def test_same_frozen_request_can_prepare_a_second_retry(self):
        from modules import utilities
        from modules.mapped_assets import prepare_active_mapped_frames

        with tempfile.TemporaryDirectory() as directory:
            mapping_directory = os.path.join(
                directory,
                "temp",
                "clip-mapping-task",
            )
            os.makedirs(mapping_directory)
            original = os.path.join(mapping_directory, "0001.png")
            with open(original, "wb") as frame:
                frame.write(b"original")
            request = self._mapped_request(directory, original)

            with request.activate():
                first = prepare_active_mapped_frames(
                    request,
                    "file-task-1",
                )
            utilities.cleanup_task_artifacts(
                request.target_path,
                "",
                "file-task-1",
            )
            with request.activate():
                second = prepare_active_mapped_frames(
                    request,
                    "file-task-2",
                )

            self.assertEqual(request.mapped_frame_paths, (original,))
            self.assertFalse(os.path.isfile(first[0]))
            self.assertTrue(os.path.isfile(second[0]))

    def test_successful_task_cleans_original_mapping_assets(self):
        from modules.file_task import FileTaskContext

        with tempfile.TemporaryDirectory() as directory:
            mapping_directory = os.path.join(
                directory,
                "temp",
                "clip-mapping-task",
            )
            os.makedirs(mapping_directory)
            original = os.path.join(mapping_directory, "0001.png")
            with open(original, "wb") as frame:
                frame.write(b"original")
            request = self._mapped_request(directory, original)
            tracker = ProgressTracker(ProgressPlan.video(False, False))
            context = FileTaskContext.create(
                request=request,
                tracker=tracker,
                cancel_token=None,
            )

            context.execute(
                lambda active_tracker, *_args: active_tracker.succeeded()
            )

            self.assertFalse(os.path.exists(mapping_directory))

    def test_close_cleans_mapping_directory_without_queued_slot(self):
        from modules import ui

        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "clip.mp4")
            tracker = ProgressTracker(
                ProgressPlan.mapping(),
                task_id="mapping-task",
            )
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
            worker.isRunning.return_value = True
            worker.progress_tracker = tracker
            worker.cancel_token.request_cancel.return_value = True
            window = types.SimpleNamespace(
                _start_worker=None,
                _preview_worker=None,
                _map_worker=worker,
                _live_start_worker=None,
                _map_target_path=target,
                _destroy_cb=Mock(),
            )

            with patch.object(ui, "_WEBCAM_PREVIEW", None):
                ui.MainWindow.closeEvent(window, Mock())

            self.assertFalse(os.path.exists(task_directory))


if __name__ == "__main__":
    unittest.main()
