"""Tenant-scoped organization, branch, and membership administration."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.db.session import get_db
from app.core.tenant import set_tenant_context
from app.models.identity import (
    AuditEvent, Branch, Membership, MembershipRole, Organization,
    OrganizationType, User,
)
from app.schemas.organization import BranchCreate, BranchStatusUpdate, MembershipCreate, PartnerCreate, PartnerStatusUpdate

router = APIRouter(prefix="/organizations", tags=["organizations"])

def require_org_role(db: Session, user: User, organization_id: UUID, roles: set[MembershipRole]) -> Membership:
    set_tenant_context(db, organization_id)
    membership = db.scalar(select(Membership).where(
        Membership.user_id == user.id,
        Membership.organization_id == organization_id,
        Membership.branch_id.is_(None),
        Membership.is_active.is_(True),
        Membership.role.in_(roles),
    ))
    if not membership:
        raise HTTPException(status_code=403, detail="Insufficient organization permissions")
    return membership

def require_branch_role(
    db: Session,
    user: User,
    organization_id: UUID,
    branch_id: UUID,
    roles: set[MembershipRole],
) -> Membership:
    set_tenant_context(db, organization_id)
    branch = db.scalar(select(Branch).where(
        Branch.id == branch_id,
        Branch.organization_id == organization_id,
        Branch.is_active.is_(True),
    ))
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    membership = db.scalar(select(Membership).where(
        Membership.user_id == user.id,
        Membership.organization_id == organization_id,
        Membership.branch_id == branch_id,
        Membership.is_active.is_(True),
        Membership.role.in_(roles),
    ))
    if not membership:
        raise HTTPException(status_code=403, detail="Insufficient branch permissions")
    return membership


def _audit(db: Session, actor: User, organization_id: UUID, action: str, resource_type: str, resource_id: UUID) -> None:
    db.add(AuditEvent(actor_user_id=actor.id, organization_id=organization_id,
                      action=action, resource_type=resource_type, resource_id=str(resource_id)))

@router.get("/mine")
def my_organizations(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(Membership, Organization).join(
        Organization, Organization.id == Membership.organization_id
    ).where(Membership.user_id == user.id, Membership.is_active.is_(True),
            Organization.is_active.is_(True))).all()
    return [{"organization_id": str(org.id), "name": org.name, "code": org.code,
             "type": org.organization_type.value, "role": membership.role.value,
             "branch_id": str(membership.branch_id) if membership.branch_id else None}
            for membership, org in rows]

@router.get("/partners")
def list_partners(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    holding_ids = db.scalars(select(Membership.organization_id).where(
        Membership.user_id == user.id,
        Membership.branch_id.is_(None),
        Membership.is_active.is_(True),
        Membership.role == MembershipRole.SUPER_ADMIN,
    )).all()
    if not holding_ids:
        raise HTTPException(status_code=403, detail="Holding super-admin access required")
    partners = db.scalars(select(Organization).where(
        Organization.parent_id.in_(holding_ids),
        Organization.organization_type == OrganizationType.PARTNER,
    ).order_by(Organization.name)).all()
    return [{"id": str(org.id), "name": org.name, "code": org.code,
             "type": org.organization_type.value, "is_active": org.is_active} for org in partners]


@router.post("/partners", status_code=status.HTTP_201_CREATED)
def create_partner(payload: PartnerCreate, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    # Only a holding-level super admin can provision a partner tenant.
    require_org_role(db, user, payload.parent_id, {MembershipRole.SUPER_ADMIN})
    parent = db.get(Organization, payload.parent_id)
    if not parent or parent.organization_type != OrganizationType.HOLDING or not parent.is_active:
        raise HTTPException(status_code=400, detail="A partner must belong to an active holding organization")
    admin = db.get(User, payload.initial_admin_user_id)
    if not admin or not admin.is_active:
        raise HTTPException(status_code=404, detail="Initial partner administrator not found")
    partner = Organization(parent_id=parent.id, organization_type=OrganizationType.PARTNER,
                           name=payload.name.strip(), code=payload.code.upper())
    db.add(partner)
    try:
        db.flush()
        # Switch the RLS scope to the newly-created partner before provisioning
        # its first administrator membership.
        set_tenant_context(db, partner.id)
        db.add(Membership(user_id=admin.id, organization_id=partner.id,
                          role=MembershipRole.PARTNER_ADMIN))
        _audit(db, user, partner.id, "organization.partner.create", "organization", partner.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Partner code already exists")
    return {"id": str(partner.id), "name": partner.name, "code": partner.code,
            "type": partner.organization_type.value}


@router.patch("/partners/{partner_id}/status")
def update_partner_status(
    partner_id: UUID,
    payload: PartnerStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Activate or suspend a partner tenant under a holding super-admin."""
    holding_ids = db.scalars(select(Membership.organization_id).where(
        Membership.user_id == user.id,
        Membership.branch_id.is_(None),
        Membership.is_active.is_(True),
        Membership.role == MembershipRole.SUPER_ADMIN,
    )).all()
    if not holding_ids:
        raise HTTPException(status_code=403, detail="Holding super-admin access required")

    partner = db.scalar(select(Organization).where(
        Organization.id == partner_id,
        Organization.parent_id.in_(holding_ids),
        Organization.organization_type == OrganizationType.PARTNER,
    ).with_for_update())
    if not partner:
        raise HTTPException(status_code=404, detail="Partner organization not found")

    changed = partner.is_active != payload.is_active
    if changed:
        partner.is_active = payload.is_active
        _audit(
            db, user, partner.id,
            "organization.partner.activate" if payload.is_active else "organization.partner.deactivate",
            "organization", partner.id,
        )
        db.commit()

    return {
        "id": str(partner.id),
        "name": partner.name,
        "code": partner.code,
        "is_active": partner.is_active,
        "changed": changed,
    }

@router.post("/{organization_id}/branches", status_code=status.HTTP_201_CREATED)
def create_branch(organization_id: UUID, payload: BranchCreate,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    branch = Branch(organization_id=organization.id, name=payload.name.strip(), code=payload.code.upper())
    db.add(branch)
    try:
        db.flush()
        _audit(db, user, organization.id, "organization.branch.create", "branch", branch.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Branch code already exists in this partner")
    return {"id": str(branch.id), "organization_id": str(organization.id),
            "name": branch.name, "code": branch.code}

@router.post("/{organization_id}/memberships", status_code=status.HTTP_201_CREATED)
def create_membership(organization_id: UUID, payload: MembershipCreate,
                      db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    target_user = db.get(User, payload.user_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    if not target_user or not target_user.is_active:
        raise HTTPException(status_code=404, detail="User not found")
    # Partner admins may assign operational roles only, never partner or holding administrators.
    allowed = {MembershipRole.BRANCH_MANAGER, MembershipRole.CASHIER, MembershipRole.MEMBER}
    if payload.role not in allowed:
        raise HTTPException(status_code=403, detail="Partner admins cannot grant administrative roles")
    if payload.role in {MembershipRole.BRANCH_MANAGER, MembershipRole.CASHIER} and payload.branch_id is None:
        raise HTTPException(status_code=400, detail="Branch managers and cashiers must be assigned to a branch")
    if payload.branch_id is not None:
        branch = db.get(Branch, payload.branch_id)
        if not branch or branch.organization_id != organization_id or not branch.is_active:
            raise HTTPException(status_code=400, detail="Branch does not belong to this partner")
    existing = db.scalar(select(Membership).where(
        Membership.user_id == payload.user_id,
        Membership.organization_id == organization_id,
        Membership.branch_id == payload.branch_id,
    ))
    if existing:
        raise HTTPException(status_code=409, detail="Membership already exists")
    membership = Membership(user_id=target_user.id, organization_id=organization_id,
                            branch_id=payload.branch_id, role=payload.role)
    db.add(membership)
    db.flush()
    _audit(db, user, organization_id, "organization.membership.create", "membership", membership.id)
    db.commit()
    return {"id": str(membership.id), "user_id": str(target_user.id),
            "organization_id": str(organization_id),
            "branch_id": str(payload.branch_id) if payload.branch_id else None,
            "role": membership.role.value}

@router.get("/{organization_id}/branches")
def list_branches(organization_id: UUID, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {
        MembershipRole.PARTNER_ADMIN,
    })
    branches = db.scalars(select(Branch).where(
        Branch.organization_id == organization_id
    ).order_by(Branch.name)).all()
    return [{"id": str(branch.id), "name": branch.name, "code": branch.code,
             "is_active": branch.is_active}
            for branch in branches]


@router.patch("/{organization_id}/branches/{branch_id}/status")
def update_branch_status(
    organization_id: UUID,
    branch_id: UUID,
    payload: BranchStatusUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Activate or deactivate a partner branch with an auditable state transition."""
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if (
        not organization
        or organization.organization_type != OrganizationType.PARTNER
        or not organization.is_active
    ):
        raise HTTPException(status_code=404, detail="Active partner organization not found")

    branch = db.scalar(
        select(Branch)
        .where(
            Branch.id == branch_id,
            Branch.organization_id == organization_id,
        )
        .with_for_update()
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    if branch.is_active != payload.is_active:
        previous_state = branch.is_active
        branch.is_active = payload.is_active
        _audit(
            db,
            user,
            organization_id,
            "organization.branch.activate" if payload.is_active else "organization.branch.deactivate",
            "branch",
            branch.id,
        )
        db.commit()
    else:
        previous_state = branch.is_active

    return {
        "id": str(branch.id),
        "organization_id": str(organization_id),
        "name": branch.name,
        "code": branch.code,
        "is_active": branch.is_active,
        "changed": previous_state != branch.is_active,
    }
