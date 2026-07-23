import inspect
import unittest


class CoreProgressContractTests(unittest.TestCase):
    def test_start_accepts_optional_progress_context(self):
        from modules import core

        parameters = inspect.signature(core.start).parameters

        self.assertIsNone(parameters["progress_tracker"].default)
        self.assertIsNone(parameters["cancel_token"].default)


if __name__ == "__main__":
    unittest.main()
