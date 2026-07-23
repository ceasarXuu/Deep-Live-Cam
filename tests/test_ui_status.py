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


if __name__ == "__main__":
    unittest.main()
