from uuid import UUID
from pydantic import BaseModel, EmailStr, Field


class MerchantCreate(BaseModel):
    branch_id: UUID
    merchant_code: str = Field(min_length=2, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    display_name: str = Field(min_length=2, max_length=160)
    category: str | None = Field(default=None, max_length=80)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: EmailStr | None = None


from typing import Literal


class MerchantStatusUpdate(BaseModel):
    status: Literal["active", "suspended"]
