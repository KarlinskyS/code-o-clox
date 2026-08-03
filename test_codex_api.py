import json
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from codex_api import (
    CredentialsError,
    Usage,
    fetch_usage,
    window_label_key,
    RateWindow,
)
from i18n import t

SAMPLE_PAYLOAD = {
    "user_id": "user-test",
    "account_id": "user-test",
    "email": "test@example.com",
    "plan_type": "plus",
    "rate_limit": {
        "allowed": True,
        "limit_reached": False,
        "primary_window": {
            "used_percent": 56,
            "limit_window_seconds": 604800,
            "reset_after_seconds": 432310,
            "reset_at": 1786205613,
        },
        "secondary_window": None,
    },
    "code_review_rate_limit": None,
    "additional_rate_limits": None,
    "credits": {
        "has_credits": False,
        "unlimited": False,
        "overage_limit_reached": False,
        "balance": "0",
        "approx_local_messages": [0, 0],
        "approx_cloud_messages": [0, 0],
    },
    "spend_control": {"reached": False, "individual_limit": None},
    "rate_limit_reached_type": None,
    "promo": None,
    "rate_limit_reset_credits": {
        "available_count": 1,
        "applicable_available_count": 0,
    },
}


def _mock_response(payload: dict) -> MagicMock:
    body = json.dumps(payload).encode()
    mock_resp = MagicMock()
    mock_resp.read.return_value = body
    mock_resp.__enter__.return_value = mock_resp
    mock_resp.__exit__.return_value = False
    return mock_resp


class FetchUsageTest(unittest.TestCase):
    def test_raises_rate_limit_error_when_429_mock_is_enabled(self):
        with patch.dict(os.environ, {"CODE_OCLOX_MOCK_429": "60"}):
            with self.assertRaises(CredentialsError) as context:
                fetch_usage()

        self.assertEqual(context.exception.retry_after, 60)
        self.assertIn("429", str(context.exception))

    def test_raises_not_signed_in_error_when_no_auth_mock_is_enabled(self):
        with patch.dict(os.environ, {"CODE_OCLOX_MOCK_NO_AUTH": "1"}):
            with self.assertRaises(CredentialsError) as context:
                fetch_usage()

        self.assertEqual(str(context.exception), t("err_no_creds"))
        self.assertEqual(context.exception.title, t("err_no_creds_title"))
        self.assertEqual(context.exception.detail, t("err_no_creds_detail"))

    def test_parses_sample_wham_payload(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CODE_OCLOX_MOCK_429", None)
            os.environ.pop("CODE_OCLOX_MOCK_NO_AUTH", None)
            with patch("codex_api._read_tokens", return_value=("fake-token", "acct-1")):
                with patch(
                    "codex_api.urllib.request.urlopen",
                    return_value=_mock_response(SAMPLE_PAYLOAD),
                ):
                    usage = fetch_usage()

        self.assertIsInstance(usage, Usage)
        self.assertEqual(usage.percent, 56.0)
        self.assertEqual(usage.plan, "Plus")
        self.assertIsNone(usage.secondary)
        self.assertIsNone(usage.credits)  # zero balance, not interesting
        self.assertEqual(usage.reset_credits_available, 1)
        self.assertFalse(usage.limit_reached)
        self.assertEqual(
            usage.resets_at,
            datetime(2026, 8, 8, 16, 13, 33, tzinfo=timezone.utc),
        )
        self.assertEqual(window_label_key(usage.primary), "weekly")

    def test_parses_secondary_and_credits(self):
        payload = json.loads(json.dumps(SAMPLE_PAYLOAD))
        payload["rate_limit"]["secondary_window"] = {
            "used_percent": 12,
            "limit_window_seconds": 18000,
            "reset_after_seconds": 9000,
            "reset_at": 1785800000,
        }
        payload["credits"] = {
            "has_credits": True,
            "unlimited": False,
            "overage_limit_reached": False,
            "balance": "42.5",
        }
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CODE_OCLOX_MOCK_429", None)
            os.environ.pop("CODE_OCLOX_MOCK_NO_AUTH", None)
            with patch("codex_api._read_tokens", return_value=("fake-token", "acct-1")):
                with patch(
                    "codex_api.urllib.request.urlopen",
                    return_value=_mock_response(payload),
                ):
                    usage = fetch_usage()

        self.assertIsNotNone(usage.secondary)
        self.assertEqual(usage.secondary.percent, 12.0)
        self.assertEqual(window_label_key(usage.secondary), "five_hour")
        self.assertIsNotNone(usage.credits)
        self.assertEqual(usage.credits.balance, "42.5")

    def test_missing_auth_file_raises_not_signed_in(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CODE_OCLOX_MOCK_429", None)
            os.environ.pop("CODE_OCLOX_MOCK_NO_AUTH", None)
            with patch("codex_api.CODEX_AUTH_PATH") as path:
                path.is_file.return_value = False
                with self.assertRaises(CredentialsError) as context:
                    fetch_usage()
        self.assertEqual(context.exception.title, t("err_no_creds_title"))

    def test_window_label_keys(self):
        self.assertEqual(
            window_label_key(RateWindow(0, None, 604800)), "weekly"
        )
        self.assertEqual(
            window_label_key(RateWindow(0, None, 18000)), "five_hour"
        )
        self.assertEqual(
            window_label_key(RateWindow(0, None, 3600)), "short_window"
        )


if __name__ == "__main__":
    unittest.main()
