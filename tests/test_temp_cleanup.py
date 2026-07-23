import os
import tempfile
import types
import unittest
from unittest.mock import patch

from modules.progress import (
    CancellationToken,
    ProgressPlan,
    ProgressTracker,
    TaskCancelled,
    TaskState,
)


class StagedOutputTests(unittest.TestCase):
    def test_failed_mapped_task_preserves_frames_for_retry(self):
        from modules import core
        from modules.file_task import FileTaskContext
        from modules.task_request import FileTaskRequest

        with tempfile.TemporaryDirectory() as directory:
            frame_directory = os.path.join(
                directory,
                "temp",
                "clip-mapping-task",
            )
            os.makedirs(frame_directory)
            frame_path = os.path.join(frame_directory, "0001.png")
            with open(frame_path, "wb") as frame:
                frame.write(b"frame")
            with patch.multiple(
                core.modules.globals,
                source_path="/tmp/source.png",
                target_path=os.path.join(directory, "clip.mp4"),
                output_path=os.path.join(directory, "output.mp4"),
                frame_processors=["face_swapper"],
                map_faces=True,
                keep_frames=False,
                source_target_map=[
                    {
                        "target_faces_in_frame": [
                            {"location": frame_path}
                        ]
                    }
                ],
            ):
                request = FileTaskRequest.capture()
            tracker = ProgressTracker(ProgressPlan.video(False, False))
            context = FileTaskContext.create(
                request=request,
                tracker=tracker,
                cancel_token=CancellationToken(),
            )

            context.execute(
                lambda active_tracker, _token, _staged: (
                    active_tracker.failed_status("processor failed")
                )
            )

            self.assertTrue(os.path.isfile(frame_path))

    def test_cancelled_mapped_task_removes_owned_frames(self):
        from modules import core
        from modules.file_task import FileTaskContext
        from modules.task_request import FileTaskRequest

        with tempfile.TemporaryDirectory() as directory:
            frame_directory = os.path.join(
                directory,
                "temp",
                "clip-mapping-task",
            )
            os.makedirs(frame_directory)
            frame_path = os.path.join(frame_directory, "0001.png")
            with open(frame_path, "wb") as frame:
                frame.write(b"frame")
            with patch.multiple(
                core.modules.globals,
                source_path="/tmp/source.png",
                target_path=os.path.join(directory, "clip.mp4"),
                output_path=os.path.join(directory, "output.mp4"),
                frame_processors=["face_swapper"],
                map_faces=True,
                keep_frames=False,
                source_target_map=[
                    {
                        "target_faces_in_frame": [
                            {"location": frame_path}
                        ]
                    }
                ],
            ):
                request = FileTaskRequest.capture()
            tracker = ProgressTracker(ProgressPlan.video(False, False))
            context = FileTaskContext.create(
                request=request,
                tracker=tracker,
                cancel_token=CancellationToken(),
            )

            context.execute(
                lambda *_args: (_ for _ in ()).throw(TaskCancelled())
            )

            self.assertFalse(os.path.exists(frame_directory))

    def test_map_faces_uses_mapping_task_directory_for_encoding(self):
        from modules import core, task_runtime, utilities

        with tempfile.TemporaryDirectory() as directory:
            target = os.path.join(directory, "clip.mp4")
            mapping_tracker = ProgressTracker(ProgressPlan.mapping())
            token = CancellationToken()
            with task_runtime.activate(mapping_tracker, token):
                mapping_directory = utilities.get_temp_directory_path(
                    target
                )
            frame_path = os.path.join(mapping_directory, "0001.png")
            with patch.multiple(
                core.modules.globals,
                map_faces=True,
                source_target_map=[
                    {
                        "target_faces_in_frame": [
                            {"location": frame_path}
                        ]
                    }
                ],
            ):
                self.assertEqual(
                    utilities.get_temp_directory_path(target),
                    mapping_directory,
                )
    def test_commit_replaces_existing_output_only_after_staging(self):
        from modules import utilities

        with tempfile.TemporaryDirectory() as directory:
            output_path = os.path.join(directory, "output.mp4")
            staged_path = utilities.get_staged_output_path(
                output_path,
                "task-1",
            )
            with open(output_path, "wb") as file:
                file.write(b"old")
            with open(staged_path, "wb") as file:
                file.write(b"new")

            with open(output_path, "rb") as file:
                self.assertEqual(file.read(), b"old")
            utilities.commit_staged_output(staged_path, output_path)

            with open(output_path, "rb") as file:
                self.assertEqual(file.read(), b"new")
            self.assertFalse(os.path.exists(staged_path))

    def test_cleanup_removes_only_current_task_artifacts(self):
        from modules import utilities

        with tempfile.TemporaryDirectory() as directory:
            target_path = os.path.join(directory, "target.mp4")
            output_path = os.path.join(directory, "output.mp4")
            staged_path = utilities.get_staged_output_path(
                output_path,
                "task-1",
            )
            for path in (target_path, output_path, staged_path):
                with open(path, "wb") as file:
                    file.write(b"data")
            utilities.create_temp(target_path)
            temp_file = utilities.get_temp_output_path(target_path)
            with open(temp_file, "wb") as file:
                file.write(b"partial")

            with patch.object(
                utilities.modules.globals,
                "keep_frames",
                False,
            ):
                utilities.cleanup_task_artifacts(
                    target_path,
                    staged_path,
                )

            self.assertTrue(os.path.exists(target_path))
            self.assertTrue(os.path.exists(output_path))
            self.assertFalse(os.path.exists(staged_path))
            self.assertFalse(
                os.path.exists(
                    utilities.get_temp_directory_path(target_path)
                )
            )

    def test_cancelled_image_keeps_existing_output_untouched(self):
        from modules import core

        with tempfile.TemporaryDirectory() as directory:
            source_path = os.path.join(directory, "source.png")
            target_path = os.path.join(directory, "target.png")
            output_path = os.path.join(directory, "output.png")
            with open(source_path, "wb") as file:
                file.write(b"source")
            with open(target_path, "wb") as file:
                file.write(b"target")
            with open(output_path, "wb") as file:
                file.write(b"existing")

            token = CancellationToken()
            processed_paths = []

            def process_image(_source, target, output):
                processed_paths.append((target, output))
                with open(output, "wb") as file:
                    file.write(b"partial")
                token.request_cancel()

            processor = types.SimpleNamespace(
                NAME="FACE-SWAPPER",
                pre_check=lambda: True,
                pre_start=lambda: True,
                process_image=process_image,
            )
            tracker = ProgressTracker(
                ProgressPlan.image(enhancer_enabled=False)
            )

            with patch.multiple(
                core.modules.globals,
                source_path=source_path,
                target_path=target_path,
                output_path=output_path,
                frame_processors=["face_swapper"],
                nsfw_filter=False,
                keep_frames=False,
            ), patch.object(
                core,
                "get_frame_processors_modules",
                return_value=[processor],
            ):
                core.start(tracker, token)

            self.assertEqual(tracker.snapshot.state, TaskState.CANCELLED)
            with open(output_path, "rb") as file:
                self.assertEqual(file.read(), b"existing")
            self.assertNotEqual(processed_paths[0][1], output_path)
            self.assertFalse(os.path.exists(processed_paths[0][1]))


if __name__ == "__main__":
    unittest.main()
