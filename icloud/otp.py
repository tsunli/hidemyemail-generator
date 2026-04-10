from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path


def _clean_otp(raw: str) -> str | None:
    code = raw.strip()
    return code if code.isdigit() else None


def extract_otp_from_text(text: str) -> str | None:
    match = re.search(r"(?<!\d)(\d{6})(?!\d)", text)
    return match.group(1) if match else None


def resolve_otp_code() -> str | None:
    direct = _clean_otp(os.environ.get("APPLE_2FA_CODE", ""))
    if direct:
        return direct

    file_path = os.environ.get("APPLE_2FA_CODE_FILE", "").strip()
    if file_path:
        candidate = _clean_otp(Path(file_path).read_text(encoding="utf-8"))
        if candidate:
            return candidate

    command = os.environ.get("APPLE_2FA_CODE_CMD", "").strip()
    if command:
        result = subprocess.run(
            command,
            shell=True,
            check=False,
            capture_output=True,
            text=True,
        )
        candidate = _clean_otp(result.stdout) or extract_otp_from_text(result.stdout)
        if candidate:
            return candidate

    return None


def has_configured_otp_source() -> bool:
    return any(
        os.environ.get(name, "").strip()
        for name in ("APPLE_2FA_CODE", "APPLE_2FA_CODE_FILE", "APPLE_2FA_CODE_CMD")
    )


def otp_entry_mode() -> str:
    return "auto" if has_configured_otp_source() else "browser"


def wait_for_otp_code(timeout_seconds: int = 120, interval_seconds: int = 5) -> str | None:
    deadline = time.time() + timeout_seconds
    while time.time() <= deadline:
        code = resolve_otp_code()
        if code:
            return code
        time.sleep(interval_seconds)
    return None
