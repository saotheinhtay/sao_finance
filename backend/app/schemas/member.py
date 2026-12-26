from uuid import UUID
from pydantic import BaseModel, Field


class MemberCreate(BaseModel):
    user_id: UUID
    member_number: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    phone: str | None = Field(default=None, max_length=32)


class MemberRead(BaseModel):
    id: UUID
    organization_id: UUID
    user_id: UUID
    member_number: str
    phone: str | None
    status: str
    joined_at: str


class MemberStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(active|suspended)$")
