import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from codex_api import Usage, RateWindow
from codeoclox import AppDelegate, THRESHOLDS


def usage(percent: float, resets_at: datetime) -> Usage:
    return Usage(
        primary=RateWindow(percent=percent, resets_at=resets_at, window_seconds=604800),
        secondary=None,
        plan="Plus",
        limit_reached=False,
        allowed=True,
        credits=None,
        reset_credits_available=0,
        spend_control_reached=False,
    )


class NotifyTest(unittest.TestCase):
    def setUp(self):
        self.delegate = AppDelegate.alloc().init()
        self.reset_at = datetime(2026, 8, 8, 17, 33, 33, tzinfo=timezone.utc)
        self.delegate._last_percent = 10.0
        self.delegate._last_resets_at = self.reset_at
        self.delegate._notified_thresholds = set()

    def test_reset_ignores_sub_minute_jitter(self):
        with patch("codeoclox.notify") as notify_mock:
            self.delegate._maybe_notify(
                usage(10, self.reset_at + timedelta(milliseconds=180))
            )
        notify_mock.assert_not_called()

    def test_reset_fires_on_material_boundary_move(self):
        with patch("codeoclox.notify") as notify_mock:
            self.delegate._maybe_notify(
                usage(5, self.reset_at + timedelta(days=7))
            )
        self.assertTrue(notify_mock.called)

    def test_threshold_notifies_once(self):
        self.delegate._last_percent = 40.0
        with patch("codeoclox.notify") as notify_mock:
            self.delegate._maybe_notify(usage(55, self.reset_at))
            self.delegate._maybe_notify(usage(60, self.reset_at))
        self.assertEqual(notify_mock.call_count, 1)
        self.assertIn(50, self.delegate._notified_thresholds)
        self.assertEqual(THRESHOLDS, (50, 75, 90))


if __name__ == "__main__":
    unittest.main()
