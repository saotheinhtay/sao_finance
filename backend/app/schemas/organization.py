from uuid import UUID
from pydantic import BaseModel, Field
from app.models.identity import MembershipRole

class PartnerCreate(BaseModel):
    parent_id: UUID
    name: str = Field(min_length=2, max_length=160)
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    initial_admin_user_id: UUID

class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    code: str = Field(min_length=2, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")

class MembershipCreate(BaseModel):
    user_id: UUID
    branch_id: UUID | None = None
    role: MembershipRole

class BranchStatusUpdate(BaseModel):
    is_active: bool


class PartnerStatusUpdate(BaseModel):
    is_active: bool
