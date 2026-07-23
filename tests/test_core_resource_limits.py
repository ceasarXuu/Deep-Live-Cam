import sys
import types
import unittest
from unittest.mock import Mock, patch


class ResourceLimitTests(unittest.TestCase):
    def test_preserves_hard_limit_when_setting_data_memory_limit(self):
        from modules import core

        requested_memory = 4 * 1024 ** 3
        hard_limit = 2 ** 63 - 1
        fake_resource = types.SimpleNamespace(
            RLIMIT_DATA=object(),
            RLIM_INFINITY=hard_limit,
            getrlimit=Mock(return_value=(hard_limit, hard_limit)),
            setrlimit=Mock(),
        )

        with patch.object(core, "HAS_TENSORFLOW", False), patch.object(
            core.modules.globals, "max_memory", 4
        ), patch.object(core.platform, "system", return_value="Linux"), patch.dict(
            sys.modules, {"resource": fake_resource}
        ):
            core.limit_resources()

        fake_resource.setrlimit.assert_called_once_with(
            fake_resource.RLIMIT_DATA, (requested_memory, hard_limit)
        )

    def test_skips_data_segment_limit_on_macos(self):
        from modules import core

        hard_limit = 2 ** 63 - 1
        fake_resource = types.SimpleNamespace(
            RLIMIT_DATA=object(),
            RLIM_INFINITY=hard_limit,
            getrlimit=Mock(return_value=(hard_limit, hard_limit)),
            setrlimit=Mock(),
        )

        with patch.object(core, "HAS_TENSORFLOW", False), patch.object(
            core.modules.globals, "max_memory", 4
        ), patch.object(core.platform, "system", return_value="Darwin"), patch.dict(
            sys.modules, {"resource": fake_resource}
        ):
            core.limit_resources()

        fake_resource.setrlimit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
