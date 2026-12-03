from __future__ import annotations

import hashlib
import hmac
import time

from fastapi import Header, HTTPException, status

from app.config import settings


def issue_admin_token(pin: str) -> str:
    """Create a lightweight HMAC-signed token valid for 12 hours."""
    if not hmac.compare_digest(pin.strip(), settings.admin_pin.strip()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="รหัส PIN ผู้ดูแลระบบไม่ถูกต้อง",
        )
    exp = int(time.time()) + 12 * 3600
    payload = f"admin:{exp}"
    sig = hmac.new(
        settings.admin_secret_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"{payload}:{sig}"


def verify_admin_token(token: str) -> bool:
    parts = token.split(":")
    if len(parts) != 3 or parts[0] != "admin":
        return False
    try:
        exp = int(parts[1])
    except ValueError:
        return False
    if exp < int(time.time()):
        return False
    payload = f"{parts[0]}:{parts[1]}"
    expected = hmac.new(
        settings.admin_secret_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, parts[2])


async def require_admin(x_admin_token: str | None = Header(default=None)) -> None:
    if not x_admin_token or not verify_admin_token(x_admin_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ต้องยืนยันตัวตนผู้ดูแลระบบก่อนเข้าใช้งาน",
        )
