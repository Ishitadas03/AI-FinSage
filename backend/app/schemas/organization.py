from datetime import datetime
from typing import Optional
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class OrganizationCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)


class OrganizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    is_personal: bool
    created_at: datetime
    role: Optional[str] = None


class MembershipAddRequest(BaseModel):
    email: EmailStr
    role: str = Field("member", pattern="^(admin|member|viewer)$")


class MembershipUpdateRequest(BaseModel):
    role: str = Field(..., pattern="^(owner|admin|member|viewer)$")


class MembershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    organization_id: uuid.UUID
    role: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    created_at: datetime
