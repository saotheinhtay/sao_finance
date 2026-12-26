"""Partner-admin merchant onboarding and tenant-scoped directory."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_org_role, require_branch_role
from app.db.session import get_db
from app.models.identity import AuditEvent, Branch, Membership, MembershipRole, Organization, OrganizationType, User
from app.models.merchant import Merchant, MerchantStatus
from app.schemas.merchant import MerchantCreate, MerchantStatusUpdate

router = APIRouter(prefix="/organizations", tags=["merchants"])


@router.post("/{organization_id}/merchants", status_code=status.HTTP_201_CREATED)
def onboard_merchant(organization_id: UUID, payload: MerchantCreate,
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    branch = db.scalar(select(Branch).where(
        Branch.id == payload.branch_id,
        Branch.organization_id == organization_id,
        Branch.is_active.is_(True),
    ))
    if not branch:
        raise HTTPException(status_code=400, detail="Branch does not belong to this active partner")
    merchant = Merchant(
        organization_id=organization_id,
        branch_id=branch.id,
        merchant_code=payload.merchant_code.strip().upper(),
        display_name=payload.display_name.strip(),
        category=payload.category.strip() if payload.category else None,
        contact_phone=payload.contact_phone.strip() if payload.contact_phone else None,
        contact_email=str(payload.contact_email).lower() if payload.contact_email else None,
        status=MerchantStatus.PENDING,
    )
    db.add(merchant)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="merchant.onboard", resource_type="merchant",
                          resource_id=str(merchant.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Merchant code already exists in this branch")
    return {
        "id": str(merchant.id), "organization_id": str(organization_id),
        "branch_id": str(branch.id), "merchant_code": merchant.merchant_code,
        "display_name": merchant.display_name, "category": merchant.category,
        "status": merchant.status.value,
    }


@router.get("/{organization_id}/merchants")
def list_merchants(organization_id: UUID, branch_id: UUID | None = None,
                   limit: int = Query(default=50, ge=1, le=100),
                   offset: int = Query(default=0, ge=0),
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    query = select(Merchant).where(Merchant.organization_id == organization_id)
    if branch_id is not None:
        query = query.where(Merchant.branch_id == branch_id)
    rows = db.scalars(query.order_by(Merchant.created_at.desc()).limit(limit).offset(offset)).all()
    return [{
        "id": str(row.id), "organization_id": str(row.organization_id),
        "branch_id": str(row.branch_id), "merchant_code": row.merchant_code,
        "display_name": row.display_name, "category": row.category,
        "status": row.status.value,
    } for row in rows]



@router.get("/{organization_id}/branches/{branch_id}/merchants")
def list_branch_merchants(organization_id: UUID, branch_id: UUID,
                          db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    partner_admin = db.scalar(select(Membership.id).where(
        Membership.user_id == user.id,
        Membership.organization_id == organization_id,
        Membership.branch_id.is_(None),
        Membership.role == MembershipRole.PARTNER_ADMIN,
        Membership.is_active.is_(True),
    ))
    if partner_admin:
        from app.core.tenant import set_tenant_context
        set_tenant_context(db, organization_id)
        branch = db.scalar(select(Branch).where(
            Branch.id == branch_id, Branch.organization_id == organization_id,
            Branch.is_active.is_(True),
        ))
        if not branch:
            raise HTTPException(status_code=404, detail="Active branch not found")
    else:
        require_branch_role(
            db, user, organization_id, branch_id,
            {MembershipRole.CASHIER, MembershipRole.BRANCH_MANAGER},
        )
    rows = db.scalars(select(Merchant).where(
        Merchant.organization_id == organization_id,
        Merchant.branch_id == branch_id,
        Merchant.status == MerchantStatus.ACTIVE,
    ).order_by(Merchant.display_name)).all()
    return [{"id": str(row.id), "merchant_code": row.merchant_code,
             "display_name": row.display_name, "category": row.category,
             "status": row.status.value} for row in rows]


@router.patch("/{organization_id}/merchants/{merchant_id}/status")
def update_merchant_status(organization_id: UUID, merchant_id: UUID,
                           payload: MerchantStatusUpdate,
                           db: Session = Depends(get_db),
                           user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    merchant = db.scalar(select(Merchant).where(
        Merchant.id == merchant_id,
        Merchant.organization_id == organization_id,
    ).with_for_update())
    if not merchant:
        raise HTTPException(status_code=404, detail="Merchant not found")
    merchant.status = MerchantStatus(payload.status)
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                      action="merchant.status.update", resource_type="merchant",
                      resource_id=str(merchant.id)))
    db.commit()
    return {"id": str(merchant.id), "status": merchant.status.value}
