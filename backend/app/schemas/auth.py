from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)
    name: str = Field(default="", max_length=200)
    organization_name: str = Field(min_length=2, max_length=200)
    default_currency: str = Field(default="XOF", min_length=3, max_length=3)
    timezone: str = Field(default="Africa/Porto-Novo", max_length=64)
    language: Literal["fr", "en"] = "fr"


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class AcceptInviteIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Field(min_length=1, max_length=200)
    name: str = Field(default="", max_length=200)


class ProfileIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    language: Literal["fr", "en"] | None = None


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=1, max_length=200)


class MembershipOut(BaseModel):
    organization_id: UUID
    organization_name: str
    role: str
    permissions: list[str]
    default_currency: str
    timezone: str


class MeOut(BaseModel):
    id: UUID
    email: str
    name: str
    language: str
    is_platform_admin: bool
    memberships: list[MembershipOut]
    csrf_token: str | None = None


class OrgUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    default_currency: str | None = Field(default=None, min_length=3, max_length=3)
    timezone: str | None = Field(default=None, max_length=64)
    settings: dict | None = None


class InviteIn(BaseModel):
    email: EmailStr
    role: Literal["owner", "accountant", "clerk", "auditor"]


class MemberUpdateIn(BaseModel):
    role: Literal["owner", "accountant", "clerk", "auditor"] | None = None


class MemberOut(BaseModel):
    user_id: UUID
    email: str
    name: str
    role: str
    status: str
    since: datetime
