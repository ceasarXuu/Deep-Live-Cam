import unittest
from unittest.mock import patch

import modules.globals
from modules.task_request import FileTaskRequest


class FileTaskRequestTests(unittest.TestCase):
    def test_capture_is_immutable_and_activate_restores_globals(self):
        with patch.multiple(
            modules.globals,
            source_path="/tmp/source-a.png",
            target_path="/tmp/target-a.png",
            output_path="/tmp/output-a.png",
            frame_processors=["face_swapper"],
            keep_audio=True,
            fp_ui={"face_enhancer": False},
        ):
            request = FileTaskRequest.capture()
            modules.globals.source_path = "/tmp/source-b.png"
            modules.globals.frame_processors = ["face_enhancer"]
            modules.globals.fp_ui = {"face_enhancer": True}

            with request.activate():
                self.assertEqual(
                    modules.globals.source_path,
                    "/tmp/source-a.png",
                )
                self.assertEqual(
                    modules.globals.frame_processors,
                    ["face_swapper"],
                )
                self.assertEqual(
                    modules.globals.fp_ui,
                    {"face_enhancer": False},
                )

            self.assertEqual(
                modules.globals.source_path,
                "/tmp/source-b.png",
            )
            self.assertEqual(
                modules.globals.frame_processors,
                ["face_enhancer"],
            )
            self.assertEqual(
                modules.globals.fp_ui,
                {"face_enhancer": True},
            )


if __name__ == "__main__":
    unittest.main()
