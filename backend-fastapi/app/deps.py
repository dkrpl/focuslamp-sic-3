"""Keamanan JWT + dependency FastAPI (user login, admin, kepemilikan perangkat)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .state import AppState

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False, description="Tempel access_token dari /auth/login")


def get_state(request: Request) -> AppState:
    return request.app.state.focus


def create_access_token(state: AppState, user: dict[str, Any]) -> tuple[str, int]:
    expire_sec = state.settings.jwt_expire_hours * 3600
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user["id"],
        "role": user["role"],
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expire_sec)).timestamp()),
    }
    return jwt.encode(payload, state.settings.jwt_secret, algorithm=ALGORITHM), expire_sec


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    state: AppState = Depends(get_state),
) -> dict[str, Any]:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sesi login tidak valid atau sudah kedaluwarsa. Silakan login ulang.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None or creds.scheme.lower() != "bearer":
        raise unauthorized
    try:
        payload = jwt.decode(creds.credentials, state.settings.jwt_secret, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        raise unauthorized
    user = state.db.get_user(str(payload.get("sub", "")))
    if not user:
        raise unauthorized
    if not user["is_active"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akun ini dinonaktifkan oleh administrator.")
    return user


def require_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Hanya admin yang boleh mengakses fitur ini.")
    return user


def ensure_device_owner(state: AppState, user: dict[str, Any], device_code: str) -> str:
    """Pastikan perangkat milik user (admin boleh melihat semua). Kembalikan kode bersih."""
    code = device_code.strip()
    owner = state.db.get_device_owner_id(code)
    if owner is None and user["role"] != "admin":
        raise HTTPException(status_code=404, detail=f"Perangkat `{code}` belum ditautkan ke akunmu.")
    if owner is not None and owner != user["id"] and user["role"] != "admin":
        raise HTTPException(status_code=403, detail=f"Perangkat `{code}` milik pengguna lain.")
    return code
