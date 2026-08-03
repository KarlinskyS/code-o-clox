"""Reads Codex CLI OAuth from ~/.codex/auth.json and fetches ChatGPT/Codex
usage from the internal wham/usage endpoint.

Auth is the same credential `codex login` already stores — no separate login
flow, no Keychain, no API key. The endpoint is internal/undocumented and may
change without notice.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from i18n import t

CODEX_AUTH_PATH = Path.home() / ".codex" / "auth.json"
USAGE_URL = "https://chatgpt.com/backend-api/wham/usage"
MOCK_RATE_LIMIT_ENV = "CODE_OCLOX_MOCK_429"
MOCK_NO_AUTH_ENV = "CODE_OCLOX_MOCK_NO_AUTH"
DEFAULT_MOCK_RETRY_AFTER = 60
WEEK_SECONDS = 604800
FIVE_HOUR_SECONDS = 18000


class CredentialsError(RuntimeError):
    retry_after: int | None = None
    title: str | None = None
    detail: str | None = None


def _not_signed_in_error() -> CredentialsError:
    err = CredentialsError(t("err_no_creds"))
    err.title = t("err_no_creds_title")
    err.detail = t("err_no_creds_detail")
    return err


def _read_tokens() -> tuple[str, str]:
    if not CODEX_AUTH_PATH.is_file():
        raise _not_signed_in_error()

    try:
        payload = json.loads(CODEX_AUTH_PATH.read_text())
    except (OSError, json.JSONDecodeError) as e:
        raise CredentialsError(t("err_bad_creds")) from e

    if not isinstance(payload, dict):
        raise CredentialsError(t("err_bad_creds"))

    tokens = payload.get("tokens")
    if not isinstance(tokens, dict):
        raise CredentialsError(t("err_bad_creds"))

    access = tokens.get("access_token")
    account_id = tokens.get("account_id")
    if not access or not isinstance(access, str):
        raise CredentialsError(t("err_bad_creds"))
    if not account_id or not isinstance(account_id, str):
        raise CredentialsError(t("err_bad_creds"))
    return access, account_id


@dataclass
class RateWindow:
    percent: float
    resets_at: datetime | None
    window_seconds: int | None

    @property
    def minutes_to_reset(self) -> int | None:
        if self.resets_at is None:
            return None
        delta = self.resets_at - datetime.now(timezone.utc)
        return max(0, int(delta.total_seconds() // 60))


@dataclass
class Credits:
    has_credits: bool
    unlimited: bool
    balance: str
    overage_limit_reached: bool

    @property
    def is_interesting(self) -> bool:
        if self.unlimited or self.overage_limit_reached:
            return True
        if self.has_credits:
            return True
        bal = (self.balance or "0").strip()
        return bal not in {"", "0", "0.0", "0.00"}


@dataclass
class Usage:
    primary: RateWindow
    secondary: RateWindow | None
    plan: str
    limit_reached: bool
    allowed: bool
    credits: Credits | None
    reset_credits_available: int
    spend_control_reached: bool

    @property
    def percent(self) -> float:
        """Primary-window percent — used by menubar title and notifications."""
        return self.primary.percent

    @property
    def resets_at(self) -> datetime | None:
        return self.primary.resets_at


def _plan_label(plan_type: str | None) -> str:
    if not plan_type:
        return "Codex"
    text = str(plan_type).strip()
    if not text:
        return "Codex"
    # plus → Plus, pro → Pro, team → Team, free → Free
    return text.replace("_", " ").title()


def _parse_window(raw: dict | None) -> RateWindow | None:
    if not raw or not isinstance(raw, dict):
        return None

    percent = float(raw.get("used_percent") or 0.0)
    window_seconds = raw.get("limit_window_seconds")
    if window_seconds is not None:
        try:
            window_seconds = int(window_seconds)
        except (TypeError, ValueError):
            window_seconds = None

    resets_at: datetime | None = None
    reset_at = raw.get("reset_at")
    if reset_at is not None:
        try:
            # unix epoch seconds (int or float)
            resets_at = datetime.fromtimestamp(float(reset_at), tz=timezone.utc)
        except (TypeError, ValueError, OSError):
            resets_at = None

    if resets_at is None:
        after = raw.get("reset_after_seconds")
        if after is not None:
            try:
                resets_at = datetime.now(timezone.utc) + timedelta(seconds=float(after))
            except (TypeError, ValueError):
                resets_at = None

    return RateWindow(percent=percent, resets_at=resets_at, window_seconds=window_seconds)


def _parse_credits(raw: dict | None) -> Credits | None:
    if not raw or not isinstance(raw, dict):
        return None
    credits = Credits(
        has_credits=bool(raw.get("has_credits")),
        unlimited=bool(raw.get("unlimited")),
        balance=str(raw.get("balance") if raw.get("balance") is not None else "0"),
        overage_limit_reached=bool(raw.get("overage_limit_reached")),
    )
    return credits if credits.is_interesting else None


def _mock_rate_limit_error() -> CredentialsError | None:
    value = os.environ.get(MOCK_RATE_LIMIT_ENV)
    if value is None:
        return None
    retry_after = int(value) if value.isdigit() else DEFAULT_MOCK_RETRY_AFTER
    err = CredentialsError(
        t("err_rate_limited", retry=t("err_rate_limited_retry", s=retry_after))
    )
    err.retry_after = retry_after
    return err


def _request_headers(access_token: str, account_id: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {access_token}",
        "ChatGPT-Account-Id": account_id,
        "Accept": "application/json",
        "User-Agent": "code-o-clox/1.0",
    }


def window_label_key(window: RateWindow) -> str:
    """Map window length to an i18n key used by the card."""
    secs = window.window_seconds
    if secs is None:
        return "weekly"
    # Tolerate small drift around known boundaries.
    if abs(secs - FIVE_HOUR_SECONDS) <= 300:
        return "five_hour"
    if abs(secs - WEEK_SECONDS) <= 3600:
        return "weekly"
    if secs < 86400:
        return "short_window"
    return "weekly"


def fetch_usage(timeout: float = 10.0) -> Usage:
    if os.environ.get(MOCK_NO_AUTH_ENV):
        raise _not_signed_in_error()

    mock_error = _mock_rate_limit_error()
    if mock_error is not None:
        raise mock_error

    access, account_id = _read_tokens()
    req = urllib.request.Request(
        USAGE_URL, headers=_request_headers(access, account_id)
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")
        if e.code in (401, 403):
            raise _not_signed_in_error() from e
        if e.code == 429:
            retry_after_hdr = e.headers.get("Retry-After")
            retry_suffix = (
                t("err_rate_limited_retry", s=retry_after_hdr)
                if retry_after_hdr
                else ""
            )
            err = CredentialsError(t("err_rate_limited", retry=retry_suffix))
            err.retry_after = (
                int(retry_after_hdr)
                if retry_after_hdr and retry_after_hdr.isdigit()
                else None
            )
            raise err from e
        raise CredentialsError(t("err_api", code=e.code, body=body[:200])) from e
    except urllib.error.URLError as e:
        raise CredentialsError(t("err_unexpected", err=e)) from e
    except json.JSONDecodeError as e:
        raise CredentialsError(t("err_unexpected", err=e)) from e

    if not isinstance(payload, dict):
        raise CredentialsError(t("err_unexpected", err="unexpected response shape"))

    rate = payload.get("rate_limit") or {}
    if not isinstance(rate, dict):
        rate = {}

    primary = _parse_window(rate.get("primary_window"))
    if primary is None:
        raise CredentialsError(t("err_unexpected", err="missing primary_window"))

    secondary = _parse_window(rate.get("secondary_window"))
    credits = _parse_credits(payload.get("credits"))

    reset_block = payload.get("rate_limit_reset_credits") or {}
    reset_available = 0
    if isinstance(reset_block, dict):
        try:
            reset_available = int(reset_block.get("available_count") or 0)
        except (TypeError, ValueError):
            reset_available = 0

    spend = payload.get("spend_control") or {}
    spend_reached = bool(spend.get("reached")) if isinstance(spend, dict) else False

    return Usage(
        primary=primary,
        secondary=secondary,
        plan=_plan_label(payload.get("plan_type")),
        limit_reached=bool(rate.get("limit_reached")),
        allowed=bool(rate.get("allowed", True)),
        credits=credits,
        reset_credits_available=max(0, reset_available),
        spend_control_reached=spend_reached,
    )


if __name__ == "__main__":
    u = fetch_usage()
    print(
        f"primary: {u.primary.percent:.0f}%  reset in {u.primary.minutes_to_reset} min "
        f"({u.primary.resets_at})  plan={u.plan}  secondary={u.secondary}"
    )
    if u.credits:
        print(f"credits: balance={u.credits.balance} unlimited={u.credits.unlimited}")
    if u.reset_credits_available:
        print(f"reset credits available: {u.reset_credits_available}")
