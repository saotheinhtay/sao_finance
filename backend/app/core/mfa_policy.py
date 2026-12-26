"""Centralized policy for mandatory MFA on privileged memberships."""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.identity import Membership, MembershipRole

PRIVILEGED_ROLES = (
    MembershipRole.SUPER_ADMIN,
    MembershipRole.FINANCE_DIRECTOR,
    MembershipRole.AUDITOR,
    MembershipRole.PARTNER_ADMIN,
    MembershipRole.BRANCH_MANAGER,
    MembershipRole.CASHIER,
)


def user_requires_mfa(db: Session, user_id: UUID) -> bool:
    """Return true when any active membership grants a privileged role."""
    return db.scalar(
        select(Membership.id)
        .where(
            Membership.user_id == user_id,
            Membership.is_active.is_(True),
            Membership.role.in_(PRIVILEGED_ROLES),
        )
        .limit(1)
    ) is not None
