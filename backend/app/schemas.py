"""Pydantic schemas for API I/O."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, EmailStr, Field


# --- auth ---
class SignupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str = ""
    system_role: str = "client"  # "client" for owners; CPA accounts set by admin


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    email: str
    system_role: str


# --- workspaces ---
class WorkspaceCreate(BaseModel):
    name: str
    business_name: str
    industry: str = ""


class WorkspaceOut(BaseModel):
    id: int
    name: str
    business_name: str
    industry: str
    created_at: datetime

    class Config:
        from_attributes = True


# --- projects ---
class ProjectCreate(BaseModel):
    name: str
    pricing_objective: str = ""


class ProjectOut(BaseModel):
    id: int
    workspace_id: int
    name: str
    status: str
    pricing_objective: str
    created_at: datetime

    class Config:
        from_attributes = True


# --- notes ---
class TextNoteIn(BaseModel):
    content: str


# --- data points ---
class DataPointOut(BaseModel):
    id: int
    category: str
    key: str
    value_text: str
    value_number: Optional[float]
    unit: str
    confidence: float
    source_type: str
    source_ref: str
    needs_review: bool

    class Config:
        from_attributes = True


class DataPointUpdate(BaseModel):
    category: Optional[str] = None
    key: Optional[str] = None
    value_text: Optional[str] = None
    value_number: Optional[float] = None
    unit: Optional[str] = None
    needs_review: Optional[bool] = None


# --- runs ---
class RunCreate(BaseModel):
    pricing_objective: str


class RunOut(BaseModel):
    id: int
    project_id: int
    version_number: int
    pricing_objective: str
    status: str
    summary_markdown: str
    excel_path: str
    output_json: dict[str, Any]
    created_at: datetime

    class Config:
        from_attributes = True
