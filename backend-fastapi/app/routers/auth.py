"""Registrasi, login (JWT), dan profil pengguna."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from ..deps import create_access_token, get_current_user, get_state
from ..schemas import LoginIn, MessageOut, ProfileIn, RegisterIn, TokenOut, UserOut
from ..state import AppState

router = APIRouter(tags=["Akun"])


@router.post("/auth/register", response_model=UserOut, status_code=201, summary="Daftar akun baru (role user)")
def register(body: RegisterIn, state: AppState = Depends(get_state)):
    ok, msg, user = state.db.register_user(body.email, body.username, body.password, body.full_name)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return user


@router.post("/auth/login", response_model=TokenOut, summary="Login dengan email/username + password")
def login(body: LoginIn, state: AppState = Depends(get_state)):
    ok, msg, user = state.db.authenticate(body.identifier, body.password)
    if not ok or not user:
        raise HTTPException(status_code=401, detail=msg)
    token, expires_in = create_access_token(state, user)
    return {"access_token": token, "token_type": "bearer", "expires_in": expires_in, "user": user}


@router.get("/me", response_model=UserOut, summary="Data akun yang sedang login")
def me(user: dict[str, Any] = Depends(get_current_user)):
    return user


@router.put("/me", response_model=UserOut, summary="Ubah nama, target harian, atau password")
def update_me(body: ProfileIn, user: dict[str, Any] = Depends(get_current_user), state: AppState = Depends(get_state)):
    ok, msg = state.db.update_profile(user["id"], body.full_name, body.daily_goal_min, body.new_password)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return state.db.get_user(user["id"])
