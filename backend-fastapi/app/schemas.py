"""Skema request/response REST API FocusLamp (dipakai Streamlit & aplikasi Android)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    email: str = Field(..., examples=["budi@contoh.com"])
    username: str = Field(..., min_length=3, max_length=80)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field("", max_length=150)


class LoginIn(BaseModel):
    identifier: str = Field(..., description="Email atau username")
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    username: str
    full_name: str
    role: str
    is_active: bool
    daily_goal_min: int
    created_at: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class ProfileIn(BaseModel):
    full_name: str = Field("", max_length=150)
    daily_goal_min: int = Field(60, ge=10, le=600)
    new_password: str = Field("", max_length=128)


class MessageOut(BaseModel):
    ok: bool = True
    message: str


class DeviceOut(BaseModel):
    id: str
    device_code: str
    user_id: str | None = None
    name: str
    last_state: str
    is_demo_mode: bool
    last_seen_at: str
    owner_username: str | None = None


class ClaimIn(BaseModel):
    device_code: str = Field(..., min_length=3, max_length=64, examples=["fl-01"])
    claim_secret: str = Field(..., min_length=3, max_length=64)
    name: str = Field("", max_length=120)


class SessionCmdIn(BaseModel):
    action: Literal["start", "stop", "set_duration", "set_mode"]
    duration_min: float | None = Field(None, gt=0, le=180)
    demo: bool | None = None


class FeaturesIn(BaseModel):
    distance_cm: float = Field(..., ge=0, le=400)
    distance_std: float = Field(0.0, ge=0, le=200)
    distance_delta: float = Field(0.0, ge=-400, le=400)
    light_pct: float = Field(..., ge=0, le=100)
    dock: bool = True


class PredictIn(FeaturesIn):
    device_code: str | None = Field(None, description="Isi untuk menerapkan hasil ke lampu milikmu")
    send_to_device: bool = False


class ReflectionIn(BaseModel):
    end_tag: str | None = Field(None, max_length=80)
    end_note: str | None = Field(None, max_length=1000)
    book_title: str = Field("", max_length=200)
    pages_read: int = Field(0, ge=0, le=2000)
    summary_note: str = Field("", max_length=2000)


class ChatIn(BaseModel):
    question: str = Field(..., min_length=1, max_length=1000)
    device_code: str | None = None
    include_context: bool = False


class ChatOut(BaseModel):
    ok: bool
    reply: str
    provider_used: str
    context: dict[str, Any] | None = None


class AdminUserPatch(BaseModel):
    is_active: bool | None = None
    role: Literal["user", "admin"] | None = None


class AdminDeviceIn(BaseModel):
    device_code: str = Field(..., min_length=3, max_length=64)
    name: str = Field("", max_length=120)
