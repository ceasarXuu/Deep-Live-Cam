import os
import tempfile
import unittest
from unittest.mock import patch

from modules.progress import (
    CancellationToken,
    ProgressPlan,
    ProgressStage,
    ProgressTracker,
    TaskCancelled,
)


class _Response:
    def __init__(self, chunks):
        self._chunks = iter(chunks)
        self.headers = {
            "Content-Length": str(sum(len(chunk) for chunk in chunks))
        }

    def read(self, _size):
        return next(self._chunks, b"")


class DownloadProgressTests(unittest.TestCase):
    def test_truncated_declared_download_is_not_committed(self):
        from modules import utilities

        response = _Response([b"abc"])
        response.headers["Content-Length"] = "6"
        with tempfile.TemporaryDirectory() as directory, patch.object(
            utilities.urllib.request,
            "urlopen",
            return_value=response,
        ):
            with self.assertRaisesRegex(
                OSError,
                "expected 6 bytes, received 3",
            ):
                utilities.conditional_download(
                    directory,
                    ["https://example.test/model.onnx"],
                )

            self.assertFalse(
                os.path.exists(os.path.join(directory, "model.onnx"))
            )
            self.assertFalse(
                os.path.exists(
                    os.path.join(directory, "model.onnx.partial")
                )
            )

    def test_download_reports_real_bytes_and_commits_atomically(self):
        from modules import task_runtime, utilities

        snapshots = []
        tracker = ProgressTracker(
            ProgressPlan.image(),
            publish=snapshots.append,
        )
        token = CancellationToken()
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(
                utilities.urllib.request,
                "urlopen",
                return_value=_Response([b"abc", b"def"]),
            ), task_runtime.activate(tracker, token):
                utilities.conditional_download(
                    directory,
                    ["https://example.test/model.onnx"],
                )

            output = os.path.join(directory, "model.onnx")
            with open(output, "rb") as file:
                self.assertEqual(file.read(), b"abcdef")
            self.assertFalse(os.path.exists(output + ".partial"))

        byte_snapshots = [
            snapshot
            for snapshot in snapshots
            if snapshot.stage is ProgressStage.MODEL_DOWNLOAD
        ]
        self.assertEqual(byte_snapshots[-1].completed, 6)
        self.assertEqual(byte_snapshots[-1].total, 6)

    def test_cancelled_download_removes_partial_file(self):
        from modules import task_runtime, utilities

        token = CancellationToken()

        def publish(snapshot):
            if (
                snapshot.stage is ProgressStage.MODEL_DOWNLOAD
                and (snapshot.completed or 0) >= 3
            ):
                token.request_cancel()

        tracker = ProgressTracker(
            ProgressPlan.image(),
            publish=publish,
        )
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(
                utilities.urllib.request,
                "urlopen",
                return_value=_Response([b"abc", b"def"]),
            ), task_runtime.activate(tracker, token):
                with self.assertRaises(TaskCancelled):
                    utilities.conditional_download(
                        directory,
                        ["https://example.test/model.onnx"],
                    )

            output = os.path.join(directory, "model.onnx")
            self.assertFalse(os.path.exists(output))
            self.assertFalse(os.path.exists(output + ".partial"))


if __name__ == "__main__":
    unittest.main()
