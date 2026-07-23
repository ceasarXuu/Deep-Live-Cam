import os
import unittest
from unittest.mock import patch


class EnhancerModelConfigurationTests(unittest.TestCase):
    def test_gfpgan_model_has_project_download_source(self):
        from modules.processors.frame import face_enhancer

        self.assertEqual(face_enhancer.MODEL_FILE, "gfpgan-1024.onnx")
        self.assertEqual(
            os.path.basename(face_enhancer.MODEL_URL),
            face_enhancer.MODEL_FILE,
        )

    def test_gpen_model_urls_match_local_filenames(self):
        from modules.processors.frame import (
            face_enhancer_gpen256,
            face_enhancer_gpen512,
        )

        for enhancer in (face_enhancer_gpen256, face_enhancer_gpen512):
            with self.subTest(model=enhancer.MODEL_FILE):
                self.assertEqual(
                    os.path.basename(enhancer.MODEL_URL),
                    enhancer.MODEL_FILE,
                )
                self.assertIn(
                    "huggingface.co/facefusion/models-3.0.0",
                    enhancer.MODEL_URL,
                )

    def test_model_precheck_reports_download_failure(self):
        from modules.processors.frame import (
            face_enhancer,
            face_enhancer_gpen256,
            face_enhancer_gpen512,
        )

        for enhancer in (
            face_enhancer,
            face_enhancer_gpen256,
            face_enhancer_gpen512,
        ):
            with self.subTest(model=enhancer.MODEL_FILE), patch.object(
                enhancer.os.path, "exists", return_value=False
            ), patch(
                "modules.utilities.conditional_download",
                side_effect=OSError("offline"),
            ), patch.object(enhancer, "update_status"):
                self.assertFalse(enhancer.pre_check())

    def test_gpen_missing_model_is_not_silently_ignored(self):
        from modules.processors.frame import face_enhancer_gpen256

        with patch.object(
            face_enhancer_gpen256,
            "get_enhancer",
            side_effect=FileNotFoundError("missing model"),
        ):
            with self.assertRaisesRegex(FileNotFoundError, "missing model"):
                face_enhancer_gpen256.enhance_face(object(), object())


if __name__ == "__main__":
    unittest.main()
