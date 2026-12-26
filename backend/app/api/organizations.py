"""Organization membership and tenant-context endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.identity import Membership, Organization, User

router = APIRouter(prefix="/organizations", tags=["organizations"])

@router.get("/mine")
def my_organizations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(Membership, Organization).join(Organization, Organization.id == Membership.organization_id).where(Membership.user_id == user.id, Membership.is_active.is_(True), Organization.is_active.is_(True))).all()
    return [{"organization_id": str(org.id), "name": org.name, "code": org.code, "type": org.organization_type.value, "role": membership.role.value, "branch_id": str(membership.branch_id) if membership.branch_id else None} for membership, org in rows]

def require_membership(db: Session, user_id, organization_id, allowed_roles=None):
    query = select(Membership).where(Membership.user_id == user_id, Membership.organization_id == organization_id, Membership.is_active.is_(True))
    if allowed_roles:
        query = query.where(Membership.role.in_(allowed_roles))
    membership = db.scalar(query)
    if not membership:
        raise HTTPException(status_code=403, detail="No access to this organization")
    return membership
