"""Partner-controlled one-time invitation workflow."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_org_role
from app.core.tenant import set_tenant_context, set_invitation_context
from app.db.session import get_db
from app.models.identity import AuditEvent, Branch, Membership, MembershipRole, Organization, OrganizationType, User
from app.models.invitation import OrganizationInvitation
from app.models.member import Member, MemberStatus
from app.schemas.invitation import InvitationAccept, InvitationCreate

router = APIRouter(prefix="/organizations", tags=["invitations"])
INVITABLE_ROLES = {MembershipRole.BRANCH_MANAGER, MembershipRole.CASHIER, MembershipRole.MEMBER}


@router.post("/{organization_id}/invitations", status_code=status.HTTP_201_CREATED)
def create_invitation(organization_id: UUID, payload: InvitationCreate,
                      db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    if payload.role not in INVITABLE_ROLES:
        raise HTTPException(status_code=403, detail="Partner admins may invite branch managers, cashiers, and members only")
    if payload.role in {MembershipRole.BRANCH_MANAGER, MembershipRole.CASHIER} and payload.branch_id is None:
        raise HTTPException(status_code=422, detail="A branch is required for this operational role")
    if payload.role == MembershipRole.MEMBER and payload.branch_id is not None:
        raise HTTPException(status_code=422, detail="Member invitations must be organization-scoped")
    if payload.branch_id is not None:
        branch = db.scalar(select(Branch).where(
            Branch.id == payload.branch_id,
            Branch.organization_id == organization_id,
            Branch.is_active.is_(True),
        ))
        if not branch:
            raise HTTPException(status_code=404, detail="Active branch not found in this partner")
    email = str(payload.email).lower()
    now = datetime.now(timezone.utc)
    expired = db.scalars(select(OrganizationInvitation).where(
        OrganizationInvitation.organization_id == organization_id,
        OrganizationInvitation.email == email,
        OrganizationInvitation.accepted_at.is_(None),
        OrganizationInvitation.revoked_at.is_(None),
        OrganizationInvitation.expires_at <= now,
    )).all()
    for row in expired:
        row.revoked_at = now
    if expired:
        db.flush()
    pending = db.scalar(select(OrganizationInvitation.id).where(
        OrganizationInvitation.organization_id == organization_id,
        OrganizationInvitation.email == email,
        OrganizationInvitation.accepted_at.is_(None),
        OrganizationInvitation.revoked_at.is_(None),
    ))
    if pending:
        raise HTTPException(status_code=409, detail="A pending invitation already exists for this email")
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user:
        existing_membership = db.scalar(select(Membership.id).where(
            Membership.user_id == existing_user.id,
            Membership.organization_id == organization_id,
            Membership.branch_id == payload.branch_id,
            Membership.is_active.is_(True),
        ))
        if existing_membership:
            raise HTTPException(status_code=409, detail="User already has an active membership in this scope")
    raw_token = secrets.token_urlsafe(48)
    invitation = OrganizationInvitation(
        organization_id=organization_id, email=email, role=payload.role,
        branch_id=payload.branch_id,
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        invited_by_user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(invitation)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="organization.invitation.create",
                          resource_type="organization_invitation", resource_id=str(invitation.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Invitation conflicts with an existing request")
    return {"id": str(invitation.id), "email": invitation.email,
            "role": invitation.role.value,
            "branch_id": str(invitation.branch_id) if invitation.branch_id else None,
            "invitation_token": raw_token, "expires_at": invitation.expires_at.isoformat(),
            "delivery": "manual_secure_delivery_required"}


@router.get("/{organization_id}/invitations")
def list_invitations(organization_id: UUID, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    rows = db.scalars(select(OrganizationInvitation).where(
        OrganizationInvitation.organization_id == organization_id
    ).order_by(OrganizationInvitation.created_at.desc()).limit(100)).all()
    return [{
        "id": str(row.id), "email": row.email, "role": row.role.value,
        "branch_id": str(row.branch_id) if row.branch_id else None,
        "expires_at": row.expires_at.isoformat(),
        "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
        "revoked_at": row.revoked_at.isoformat() if row.revoked_at else None,
        "status": "accepted" if row.accepted_at else "revoked" if row.revoked_at else
                  "expired" if row.expires_at <= datetime.now(timezone.utc) else "pending",
    } for row in rows]


@router.post("/{organization_id}/invitations/accept")
def accept_invitation(organization_id: UUID, payload: InvitationAccept,
                      db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    set_tenant_context(db, organization_id)
    token_hash = hashlib.sha256(payload.token.encode("utf-8")).hexdigest()
    invitation = db.scalar(select(OrganizationInvitation).where(
        OrganizationInvitation.organization_id == organization_id,
        OrganizationInvitation.token_hash == token_hash,
    ).with_for_update())
    now = datetime.now(timezone.utc)
    if not invitation or invitation.accepted_at or invitation.revoked_at or invitation.expires_at <= now:
        raise HTTPException(status_code=409, detail="Invitation is invalid, expired, or already used")
    if invitation.email != user.email.lower():
        raise HTTPException(status_code=403, detail="Invitation email does not match the signed-in account")
    if invitation.branch_id is not None:
        branch = db.scalar(select(Branch).where(
            Branch.id == invitation.branch_id,
            Branch.organization_id == organization_id,
            Branch.is_active.is_(True),
        ))
        if not branch:
            raise HTTPException(status_code=409, detail="Invited branch is no longer active")
    existing = db.scalar(select(Membership.id).where(
        Membership.user_id == user.id,
        Membership.organization_id == organization_id,
        Membership.branch_id == invitation.branch_id,
        Membership.is_active.is_(True),
    ))
    if existing:
        raise HTTPException(status_code=409, detail="User already has an active membership in this scope")
    # Mark the invitation accepted before inserting its membership. The RLS
    # INSERT policy requires this exact, validated invitation context.
    invitation.accepted_at = now
    invitation.accepted_by_user_id = user.id
    set_invitation_context(db, invitation.id)
    db.flush()
    membership = Membership(
        user_id=user.id, organization_id=organization_id,
        branch_id=invitation.branch_id, role=invitation.role, is_active=True,
    )
    db.add(membership)
    member_id = None
    if invitation.role == MembershipRole.MEMBER:
        member = db.scalar(select(Member).where(
            Member.organization_id == organization_id,
            Member.user_id == user.id,
        ))
        if not member:
            member = Member(
                organization_id=organization_id, user_id=user.id,
                member_number="MEM-" + uuid4().hex[:12].upper(),
                status=MemberStatus.ACTIVE,
            )
            db.add(member)
            db.flush()
        member_id = str(member.id)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                      action="organization.invitation.accept",
                      resource_type="organization_invitation", resource_id=str(invitation.id)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Invitation acceptance conflicts with an existing membership")
    return {"membership_id": str(membership.id), "organization_id": str(organization_id),
            "role": membership.role.value, "branch_id": str(membership.branch_id) if membership.branch_id else None,
            "member_id": member_id}


@router.post("/{organization_id}/invitations/{invitation_id}/revoke")
def revoke_invitation(organization_id: UUID, invitation_id: UUID,
                      db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    invitation = db.scalar(select(OrganizationInvitation).where(
        OrganizationInvitation.id == invitation_id,
        OrganizationInvitation.organization_id == organization_id,
    ).with_for_update())
    if not invitation:
        raise HTTPException(status_code=404, detail="Invitation not found")
    if invitation.accepted_at or invitation.revoked_at:
        raise HTTPException(status_code=409, detail="Invitation is already closed")
    invitation.revoked_at = datetime.now(timezone.utc)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                      action="organization.invitation.revoke",
                      resource_type="organization_invitation", resource_id=str(invitation.id)))
    db.commit()
    return {"id": str(invitation.id), "status": "revoked"}
