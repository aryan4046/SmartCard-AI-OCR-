from __future__ import annotations

import re
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator

_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(v: str) -> str:
    cleaned = v.strip().lower()
    if not _EMAIL_PATTERN.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


class SocialLinks(BaseModel):
    linkedin: str = ""
    instagram: str = ""
    facebook: str = ""
    twitter: str = ""
    whatsapp: str = ""
    youtube: str = ""


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=6, max_length=128)
    workspace_name: Optional[str] = Field(default=None, max_length=120)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=6, max_length=128)


class UpdateWorkspaceRequest(BaseModel):
    workspace_name: str = Field(..., min_length=2, max_length=120)
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)


class ContactBase(BaseModel):
    person_name: str = ""
    designation: str = ""
    company_name: str = ""
    mobile_number: str = ""
    alternate_phone: str = ""
    email: str = ""
    website: str = ""
    complete_address: str = ""
    industry: str = ""
    gstin: str = ""
    social_links: dict[str, str] = Field(default_factory=dict)
    notes: str = ""
    front_image_path: Optional[str] = None
    back_image_path: Optional[str] = None
    raw_ocr_front: str = ""
    raw_ocr_back: str = ""
    detected_languages: list[str] = Field(default_factory=list)
    extraction_engine: str = "manual"
    is_verified: bool = True
    scan_date: Optional[str] = None


class ContactCreate(ContactBase):
    pass


class ContactUpdate(BaseModel):
    person_name: Optional[str] = None
    designation: Optional[str] = None
    company_name: Optional[str] = None
    mobile_number: Optional[str] = None
    alternate_phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    complete_address: Optional[str] = None
    industry: Optional[str] = None
    gstin: Optional[str] = None
    social_links: Optional[dict[str, str]] = None
    notes: Optional[str] = None
    is_verified: Optional[bool] = None
    scan_date: Optional[str] = None


class DuplicateCheckRequest(BaseModel):
    person_name: str = ""
    company_name: str = ""
    mobile_number: str = ""
    email: str = ""
    exclude_contact_id: Optional[int] = None


class BulkDeleteRequest(BaseModel):
    ids: list[int] = Field(..., min_length=1)


class ParseTextRequest(BaseModel):
    front_text: str = ""
    back_text: str = ""
