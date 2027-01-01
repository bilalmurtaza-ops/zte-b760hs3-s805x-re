"""Unit tests for tools/win_pnp_usb_watcher.py."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import win_pnp_usb_watcher as watcher


class TestWinPnpUsbWatcher(unittest.TestCase):
    def test_classify_device_id_precision(self) -> None:
        self.assertIn(
            "MASKROM",
            watcher.classify_device_id(r"USB\VID_1B8E&PID_C003\1234"),
        )
        self.assertIn(
            "AMLOGIC USB",
            watcher.classify_device_id(r"USB\VID_1B8E&PID_C004\1234"),
        )
        # Bare substring C003 in an unrelated device serial must NOT trigger Amlogic tag
        self.assertEqual(
            watcher.classify_device_id(r"USB\VID_046D&PID_C52B\ABC003DEF"),
            "",
        )

    def test_invalid_cli_args_return_error(self) -> None:
        self.assertEqual(watcher.main(["--interval-ms", "0"]), 1)
        self.assertEqual(watcher.main(["--duration", "-1"]), 1)

    def test_watch_skips_none_snapshot_without_losing_baseline(self) -> None:
        import io
        from contextlib import redirect_stdout

        seq = iter([{"DEV_A"}, None, {"DEV_A"}])
        ticks = iter([0.0, 0.0, 0.01, 0.02, 0.03, 0.04, 0.1])
        buf = io.StringIO()
        with (
            mock.patch.object(watcher, "get_pnp_device_ids", side_effect=lambda: next(seq, {"DEV_A"})),
            mock.patch.object(watcher.time, "monotonic", side_effect=lambda: next(ticks, 1.0)),
            mock.patch.object(watcher.time, "sleep"),
            redirect_stdout(buf),
        ):
            rc = watcher.watch(interval_ms=10, duration_s=0.05)
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertNotIn("+ARRIVED", out)
        self.assertNotIn("-REMOVED", out)


if __name__ == "__main__":
    unittest.main()
