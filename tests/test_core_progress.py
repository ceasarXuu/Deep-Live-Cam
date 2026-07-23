import inspect
import os
import tempfile
import types
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from modules.progress import (
    CancellationToken,
    ProgressPlan,
    ProgressStage,
    ProgressTracker,
    TaskCancelled,
    TaskState,
)


class CoreProgressContractTests(unittest.TestCase):
    def test_face_swapper_rejects_target_without_detectable_face(self):
        from modules.processors.frame import face_swapper

        source_frame = object()
        target_frame = object()
        with patch.object(
            face_swapper,
            "imread_unicode",
            side_effect=[target_frame, source_frame],
        ), patch.object(
            face_swapper,
            "get_one_face",
            side_effect=[object(), None],
        ), patch.object(
            face_swapper,
            "imwrite_unicode",
        ) as write:
            result = face_swapper.process_image(
                "/tmp/source.png",
                "/tmp/target.png",
                "/tmp/output.png",
            )

        self.assertFalse(result)
        write.assert_not_called()

    def test_face_swapper_map_mode_rejects_target_without_face(self):
        from modules.processors.frame import face_swapper

        with patch.object(
            face_swapper,
            "imread_unicode",
            return_value=object(),
        ), patch.object(
            face_swapper,
            "get_many_faces",
            return_value=[],
        ), patch.object(
            face_swapper,
            "imwrite_unicode",
        ) as write, patch.multiple(
            face_swapper.modules.globals,
            map_faces=True,
            source_target_map=[{"source": object()}],
        ):
            result = face_swapper.process_image(
                "/tmp/source.png",
                "/tmp/target.png",
                "/tmp/output.png",
            )

        self.assertFalse(result)
        write.assert_not_called()

    def test_face_swapper_map_mode_rejects_invalid_nonempty_mapping(self):
        from modules.processors.frame import face_swapper

        with patch.object(
            face_swapper,
            "imread_unicode",
            return_value=object(),
        ), patch.object(
            face_swapper,
            "get_many_faces",
            return_value=[object()],
        ), patch.object(
            face_swapper,
            "imwrite_unicode",
        ) as write, patch.object(
            face_swapper,
            "process_frame_v2",
            return_value=object(),
        ) as process, patch.multiple(
            face_swapper.modules.globals,
            map_faces=True,
            many_faces=False,
            source_target_map=[{"id": 0}],
        ):
            result = face_swapper.process_image(
                "/tmp/source.png",
                "/tmp/target.png",
                "/tmp/output.png",
            )

        self.assertFalse(result)
        write.assert_not_called()
        process.assert_not_called()

    def test_face_swapper_video_preserves_original_frame_exception(self):
        from modules.processors.frame import face_swapper

        error = RuntimeError("frame-swap-boom")
        with patch.object(
            face_swapper,
            "imread_unicode",
            return_value=object(),
        ), patch.object(
            face_swapper,
            "process_frame_v2",
            side_effect=error,
        ), patch.multiple(
            face_swapper.modules.globals,
            map_faces=True,
        ):
            with self.assertRaisesRegex(RuntimeError, "frame-swap-boom"):
                face_swapper.process_frames(
                    "/tmp/source.png",
                    ["/tmp/frame.png"],
                )

    def test_start_accepts_optional_progress_context(self):
        from modules import core

        parameters = inspect.signature(core.start).parameters

        self.assertIsNone(parameters["progress_tracker"].default)
        self.assertIsNone(parameters["cancel_token"].default)

    def test_image_flow_reports_real_stages_and_success_output(self):
        from modules import core

        stages = []
        processor = types.SimpleNamespace(
            NAME="FACE-SWAPPER",
            pre_check=lambda: True,
            pre_start=lambda: True,
            process_image=lambda *_args: True,
        )
        with tempfile.TemporaryDirectory() as directory:
            source_path = os.path.join(directory, "source.png")
            target_path = os.path.join(directory, "target.png")
            output_path = os.path.join(directory, "output.png")
            for path in (source_path, target_path):
                cv2.imwrite(path, np.zeros((8, 8, 3), dtype=np.uint8))
            tracker = ProgressTracker(
                ProgressPlan.image(enhancer_enabled=False),
                publish=lambda snapshot: stages.append(snapshot.stage),
            )

            with patch.multiple(
                core.modules.globals,
                source_path=source_path,
                target_path=target_path,
                output_path=output_path,
                frame_processors=["face_swapper"],
                nsfw_filter=False,
            ), patch.object(
                core,
                "get_frame_processors_modules",
                return_value=[processor],
            ):
                core.start(tracker, CancellationToken())

        self.assertIn(ProgressStage.PREPARE, stages)
        self.assertIn(ProgressStage.SWAP, stages)
        self.assertIn(ProgressStage.VERIFY, stages)
        self.assertEqual(tracker.snapshot.state, TaskState.SUCCEEDED)
        self.assertEqual(tracker.snapshot.output_path, output_path)

    def test_nsfw_image_uses_explicit_terminal_status(self):
        from modules import core

        processor = types.SimpleNamespace(
            NAME="FACE-SWAPPER",
            pre_check=lambda: True,
            pre_start=lambda: True,
        )
        tracker = ProgressTracker(ProgressPlan.image(False))
        with patch.multiple(
            core.modules.globals,
            source_path="/tmp/source.png",
            target_path="/tmp/target.png",
            output_path="/tmp/output.png",
            frame_processors=["face_swapper"],
            nsfw_filter=True,
        ), patch.object(
            core, "get_frame_processors_modules", return_value=[processor]
        ), patch.object(
            core.ui, "check_and_ignore_nsfw", return_value=True
        ):
            core.start(tracker, CancellationToken())

        self.assertEqual(tracker.snapshot.state, TaskState.FAILED)
        self.assertIsNone(tracker.snapshot.error_type)
        self.assertEqual(
            tracker.snapshot.error_message,
            "Processing ignored!",
        )

    def test_processor_false_does_not_replace_existing_output(self):
        from modules import core

        processor = types.SimpleNamespace(
            NAME="FACE-SWAPPER",
            pre_check=lambda: True,
            pre_start=lambda: True,
            process_image=lambda *_args: False,
        )
        with tempfile.TemporaryDirectory() as directory:
            source_path = os.path.join(directory, "source.png")
            target_path = os.path.join(directory, "target.png")
            output_path = os.path.join(directory, "output.png")
            cv2.imwrite(
                source_path,
                np.zeros((8, 8, 3), dtype=np.uint8),
            )
            cv2.imwrite(
                target_path,
                np.zeros((8, 8, 3), dtype=np.uint8),
            )
            with open(output_path, "wb") as output:
                output.write(b"existing-output")
            tracker = ProgressTracker(ProgressPlan.image(False))

            with patch.multiple(
                core.modules.globals,
                source_path=source_path,
                target_path=target_path,
                output_path=output_path,
                frame_processors=["face_swapper"],
                nsfw_filter=False,
            ), patch.object(
                core,
                "get_frame_processors_modules",
                return_value=[processor],
            ):
                core.start(tracker, CancellationToken())

            with open(output_path, "rb") as output:
                self.assertEqual(output.read(), b"existing-output")
        self.assertEqual(tracker.snapshot.state, TaskState.FAILED)

    def test_video_cancellation_does_not_enter_disk_fallback_or_commit(self):
        from modules import core

        processor = types.SimpleNamespace(
            NAME="FACE-SWAPPER",
            pre_check=lambda: True,
            pre_start=lambda: True,
        )
        tracker = ProgressTracker(
            ProgressPlan.video(
                enhancer_enabled=False,
                audio_enabled=False,
            )
        )
        token = CancellationToken()

        with patch.multiple(
            core.modules.globals,
            source_path="/tmp/source.png",
            target_path="/tmp/target.mp4",
            output_path="/tmp/output.mp4",
            frame_processors=["face_swapper"],
            nsfw_filter=False,
            keep_fps=False,
            keep_audio=False,
            map_faces=False,
        ), patch.object(
            core,
            "get_frame_processors_modules",
            return_value=[processor],
        ), patch.object(
            core,
            "process_video_in_memory",
            side_effect=TaskCancelled,
        ), patch.object(
            core,
            "extract_frames",
        ) as extract_frames, patch.object(
            core,
            "move_temp",
        ) as move_temp:
            core.start(tracker, token)

        self.assertEqual(tracker.snapshot.state, TaskState.CANCELLED)
        extract_frames.assert_not_called()
        move_temp.assert_not_called()

    def test_explicit_processor_prepare_failure_is_terminal(self):
        from modules import core

        processor = types.SimpleNamespace(
            NAME="FACE-SWAPPER",
            pre_check=lambda: True,
            pre_start=lambda: False,
        )
        tracker = ProgressTracker(
            ProgressPlan.image(enhancer_enabled=False)
        )

        with patch.multiple(
            core.modules.globals,
            source_path="/tmp/source.png",
            target_path="/tmp/target.png",
            output_path="/tmp/output.png",
            frame_processors=["face_swapper"],
            keep_audio=False,
        ), patch.object(
            core,
            "get_frame_processors_modules",
            return_value=[processor],
        ):
            core.start(tracker, CancellationToken())

        self.assertEqual(tracker.snapshot.state, TaskState.FAILED)
        self.assertIsNone(tracker.snapshot.error_type)
        self.assertIn(
            "FACE-SWAPPER",
            tracker.snapshot.error_message,
        )


if __name__ == "__main__":
    unittest.main()
