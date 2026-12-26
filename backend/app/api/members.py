"""Partner-scoped member enrollment and directory endpoints."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_org_role
from app.db.session import get_db
from app.models.identity import AuditEvent, Membership, MembershipRole, Organization, OrganizationType, User
from app.models.member import Member, MemberStatus
from app.schemas.member import MemberCreate, MemberStatusUpdate

router = APIRouter(prefix="/organizations", tags=["members"])


@router.post("/{organization_id}/members", status_code=status.HTTP_201_CREATED)
def enroll_member(organization_id: UUID, payload: MemberCreate,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    target = db.get(User, payload.user_id)
    if not target or not target.is_active:
        raise HTTPException(status_code=404, detail="Active user not found")
    if db.scalar(select(Member.id).where(Member.organization_id == organization_id,
                                          Member.user_id == target.id)):
        raise HTTPException(status_code=409, detail="User is already enrolled as a member")
    if db.scalar(select(Membership.id).where(Membership.organization_id == organization_id,
                                             Membership.user_id == target.id,
                                             Membership.branch_id.is_(None))):
        raise HTTPException(status_code=409, detail="User already has an organization-level membership")
    member = Member(organization_id=organization_id, user_id=target.id,
                    member_number=payload.member_number.strip().upper(),
                    phone=payload.phone.strip() if payload.phone else None,
                    status=MemberStatus.ACTIVE)
    membership = Membership(user_id=target.id, organization_id=organization_id,
                            branch_id=None, role=MembershipRole.MEMBER, is_active=True)
    db.add_all([member, membership])
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="member.enroll", resource_type="member",
                          resource_id=str(member.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Member number or membership already exists")
    return {
        "id": str(member.id), "organization_id": str(organization_id),
        "user_id": str(target.id), "member_number": member.member_number,
        "phone": member.phone, "status": member.status.value,
        "joined_at": member.joined_at.isoformat(),
    }


@router.get("/{organization_id}/members")
def list_members(organization_id: UUID, limit: int = Query(default=50, ge=1, le=100),
                 offset: int = Query(default=0, ge=0),
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    rows = db.scalars(select(Member).where(Member.organization_id == organization_id)
                      .order_by(Member.joined_at.desc()).limit(limit).offset(offset)).all()
    return [{
        "id": str(row.id), "organization_id": str(row.organization_id),
        "user_id": str(row.user_id), "member_number": row.member_number,
        "phone": row.phone, "status": row.status.value,
        "joined_at": row.joined_at.isoformat(),
    } for row in rows]



@router.patch("/{organization_id}/members/{member_id}/status")
def update_member_status(
    organization_id: UUID,
    member_id: UUID,
    payload: MemberStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Suspend/reactivate a member and its organization-level member access atomically."""
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")

    member = db.scalar(select(Member).where(
        Member.id == member_id,
        Member.organization_id == organization_id,
    ).with_for_update())
    if not member:
        raise HTTPException(status_code=404, detail="Member not found")

    membership = db.scalar(select(Membership).where(
        Membership.user_id == member.user_id,
        Membership.organization_id == organization_id,
        Membership.branch_id.is_(None),
        Membership.role == MembershipRole.MEMBER,
    ).with_for_update())
    if not membership:
        raise HTTPException(status_code=409, detail="Member access record is missing; contact an administrator")

    new_status = MemberStatus(payload.status)
    changed = member.status != new_status or membership.is_active != (new_status == MemberStatus.ACTIVE)
    if changed:
        member.status = new_status
        membership.is_active = new_status == MemberStatus.ACTIVE
        db.add(AuditEvent(
            actor_user_id=user.id,
            organization_id=organization_id,
            action="member.activate" if new_status == MemberStatus.ACTIVE else "member.suspend",
            resource_type="member",
            resource_id=str(member.id),
        ))
        db.commit()

    return {
        "id": str(member.id),
        "organization_id": str(organization_id),
        "user_id": str(member.user_id),
        "member_number": member.member_number,
        "status": member.status.value,
        "changed": changed,
    }
