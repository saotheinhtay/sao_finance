from uuid import UUID
from pydantic import BaseModel, EmailStr, Field
from app.models.identity import MembershipRole


class InvitationCreate(BaseModel):
    email: EmailStr
    role: MembershipRole
    branch_id: UUID | None = None


class InvitationAccept(BaseModel):
    token: str = Field(min_length=32, max_length=128)
