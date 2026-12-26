"""Tenant-scoped commercial plans, subscriptions, and fee quoting."""
import calendar
from datetime import datetime, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_org_role
from app.db.session import get_db
from app.models.identity import AuditEvent, Branch, MembershipRole, Organization, OrganizationType, User
from app.models.merchant import Merchant, MerchantStatus
from app.models.commercial import CommissionRule, OrganizationSubscription, SubscriptionPlan, SubscriptionStatus
from app.schemas.commercial import CommissionRuleCreate, FeeQuoteRequest, SubscriptionCreate, SubscriptionPlanCreate
from app.services.commercial import calculate_fee_quote

router = APIRouter(prefix="/organizations", tags=["commercial"])
FINANCE_ROLES = {MembershipRole.SUPER_ADMIN, MembershipRole.FINANCE_DIRECTOR, MembershipRole.PARTNER_ADMIN}


def _require_holding_super_admin(db: Session, user: User, organization_id: UUID) -> None:
    if not user.is_platform_user:
        raise HTTPException(status_code=403, detail="Platform administrator access required")
    require_org_role(db, user, organization_id, {MembershipRole.SUPER_ADMIN})
    org = db.get(Organization, organization_id)
    if not org or org.organization_type != OrganizationType.HOLDING or not org.is_active:
        raise HTTPException(status_code=404, detail="Holding organization not found")


def _require_finance(db: Session, user: User, organization_id: UUID) -> Organization:
    require_org_role(db, user, organization_id, FINANCE_ROLES)
    org = db.get(Organization, organization_id)
    if not org or not org.is_active:
        raise HTTPException(status_code=404, detail="Organization not found")
    return org


def _add_one_month(value: datetime) -> datetime:
    month = value.month % 12 + 1
    year = value.year + (1 if value.month == 12 else 0)
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


@router.post("/{organization_id}/commercial/plans", status_code=status.HTTP_201_CREATED)
def create_subscription_plan(organization_id: UUID, payload: SubscriptionPlanCreate,
                             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_holding_super_admin(db, user, organization_id)
    plan = SubscriptionPlan(
        code=payload.code.strip().upper(), name=payload.name.strip(),
        description=payload.description, currency=payload.currency,
        monthly_fee_minor=payload.monthly_fee_minor,
        max_branches=payload.max_branches, max_merchants=payload.max_merchants,
        features=payload.features, is_active=True,
    )
    db.add(plan)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="commercial.plan.create", resource_type="subscription_plan",
                          resource_id=str(plan.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Subscription plan code already exists")
    return {"id": str(plan.id), "code": plan.code, "name": plan.name,
            "currency": plan.currency, "monthly_fee_minor": plan.monthly_fee_minor,
            "is_active": plan.is_active}


@router.get("/{organization_id}/commercial/plans")
def list_subscription_plans(organization_id: UUID, db: Session = Depends(get_db),
                            user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    plans = db.scalars(select(SubscriptionPlan).where(
        SubscriptionPlan.is_active.is_(True)
    ).order_by(SubscriptionPlan.currency, SubscriptionPlan.monthly_fee_minor)).all()
    return [{"id": str(p.id), "code": p.code, "name": p.name,
             "currency": p.currency, "monthly_fee_minor": p.monthly_fee_minor,
             "max_branches": p.max_branches, "max_merchants": p.max_merchants,
             "features": p.features} for p in plans]


@router.post("/{organization_id}/commercial/commission-rules", status_code=status.HTTP_201_CREATED)
def create_commission_rule(organization_id: UUID, payload: CommissionRuleCreate,
                           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    org = _require_finance(db, user, organization_id)
    if payload.effective_from.tzinfo is None or (payload.effective_to and payload.effective_to.tzinfo is None):
        raise HTTPException(status_code=422, detail="Effective timestamps must include a timezone")
    if payload.effective_to and payload.effective_to <= payload.effective_from:
        raise HTTPException(status_code=422, detail="effective_to must be later than effective_from")
    rule = CommissionRule(
        organization_id=organization_id, service_code=payload.service_code.upper(),
        currency=payload.currency, version=payload.version,
        merchant_fee_bps=payload.merchant_fee_bps,
        merchant_fixed_fee_minor=payload.merchant_fixed_fee_minor,
        customer_fee_bps=payload.customer_fee_bps,
        customer_fixed_fee_minor=payload.customer_fixed_fee_minor,
        partner_share_bps=payload.partner_share_bps,
        partner_fixed_fee_minor=payload.partner_fixed_fee_minor,
        effective_from=payload.effective_from, effective_to=payload.effective_to,
        is_active=True,
    )
    db.add(rule)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=org.id,
                          action="commercial.commission_rule.create",
                          resource_type="commission_rule", resource_id=str(rule.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Commission rule version already exists")
    return {"id": str(rule.id), "service_code": rule.service_code,
            "currency": rule.currency, "version": rule.version,
            "effective_from": rule.effective_from.isoformat()}


@router.get("/{organization_id}/commercial/commission-rules")
def list_commission_rules(organization_id: UUID, service_code: str | None = None,
                          currency: str | None = None,
                          db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    query = select(CommissionRule).where(CommissionRule.organization_id == organization_id)
    if service_code:
        query = query.where(CommissionRule.service_code == service_code.upper())
    if currency:
        if currency not in {"MMK", "THB"}:
            raise HTTPException(status_code=422, detail="Currency must be MMK or THB")
        query = query.where(CommissionRule.currency == currency)
    rules = db.scalars(query.order_by(CommissionRule.service_code, CommissionRule.version.desc())).all()
    return [{
        "id": str(r.id), "service_code": r.service_code, "currency": r.currency,
        "version": r.version, "merchant_fee_bps": r.merchant_fee_bps,
        "merchant_fixed_fee_minor": r.merchant_fixed_fee_minor,
        "customer_fee_bps": r.customer_fee_bps,
        "customer_fixed_fee_minor": r.customer_fixed_fee_minor,
        "partner_share_bps": r.partner_share_bps,
        "partner_fixed_fee_minor": r.partner_fixed_fee_minor,
        "effective_from": r.effective_from.isoformat(),
        "effective_to": r.effective_to.isoformat() if r.effective_to else None,
        "is_active": r.is_active,
    } for r in rules]


@router.post("/{organization_id}/commercial/subscription",
             status_code=status.HTTP_201_CREATED)
def subscribe_partner(organization_id: UUID, payload: SubscriptionCreate,
                      db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    organization = db.get(Organization, organization_id)
    if not organization or organization.organization_type != OrganizationType.PARTNER or not organization.is_active:
        raise HTTPException(status_code=404, detail="Partner organization not found")
    plan = db.scalar(select(SubscriptionPlan).where(
        SubscriptionPlan.id == payload.plan_id,
        SubscriptionPlan.is_active.is_(True),
    ))
    if not plan:
        raise HTTPException(status_code=404, detail="Subscription plan not found")
    branch_count = db.scalar(select(func.count()).select_from(Branch).where(
        Branch.organization_id == organization_id, Branch.is_active.is_(True)
    )) or 0
    merchant_count = db.scalar(select(func.count()).select_from(Merchant).where(
        Merchant.organization_id == organization_id,
        Merchant.status == MerchantStatus.ACTIVE,
    )) or 0
    if plan.max_branches is not None and branch_count > plan.max_branches:
        raise HTTPException(status_code=409, detail="Current branch count exceeds this plan limit")
    if plan.max_merchants is not None and merchant_count > plan.max_merchants:
        raise HTTPException(status_code=409, detail="Current merchant count exceeds this plan limit")
    existing = db.scalar(select(OrganizationSubscription.id).where(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_([
            SubscriptionStatus.PENDING, SubscriptionStatus.TRIALING,
            SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE,
        ]),
    ))
    if existing:
        raise HTTPException(status_code=409, detail="Partner already has an open subscription")
    now = datetime.now(timezone.utc)
    subscription = OrganizationSubscription(
        organization_id=organization_id, plan_id=plan.id,
        status=SubscriptionStatus.ACTIVE if plan.monthly_fee_minor == 0 else SubscriptionStatus.PENDING,
        current_period_start=now, current_period_end=_add_one_month(now),
        cancel_at_period_end=False,
    )
    db.add(subscription)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="commercial.organization_subscription.create",
                          resource_type="organization_subscription",
                          resource_id=str(subscription.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Partner already has an open subscription")
    return {"id": str(subscription.id), "organization_id": str(organization_id),
            "plan_id": str(plan.id), "status": subscription.status.value,
            "current_period_start": subscription.current_period_start.isoformat(),
            "current_period_end": subscription.current_period_end.isoformat()}


@router.get("/{organization_id}/commercial/subscription")
def get_partner_subscription(organization_id: UUID,
                             db: Session = Depends(get_db),
                             user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    subscription = db.scalar(select(OrganizationSubscription).where(
        OrganizationSubscription.organization_id == organization_id,
        OrganizationSubscription.status.in_([
            SubscriptionStatus.PENDING, SubscriptionStatus.TRIALING,
            SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE,
        ]),
    ))
    if not subscription:
        raise HTTPException(status_code=404, detail="No open subscription found")
    return {"id": str(subscription.id), "organization_id": str(organization_id),
            "plan_id": str(subscription.plan_id), "status": subscription.status.value,
            "current_period_start": subscription.current_period_start.isoformat(),
            "current_period_end": subscription.current_period_end.isoformat()}


@router.post("/{organization_id}/commercial/fee-quotes")
def create_fee_quote(organization_id: UUID, payload: FeeQuoteRequest,
                     db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _require_finance(db, user, organization_id)
    now = datetime.now(timezone.utc)
    rule = db.scalar(select(CommissionRule).where(
        CommissionRule.organization_id == organization_id,
        CommissionRule.service_code == payload.service_code.upper(),
        CommissionRule.currency == payload.currency,
        CommissionRule.is_active.is_(True),
        CommissionRule.effective_from <= now,
        (CommissionRule.effective_to.is_(None) | (CommissionRule.effective_to > now)),
    ).order_by(CommissionRule.effective_from.desc(), CommissionRule.version.desc()).limit(1))
    if not rule:
        raise HTTPException(status_code=404, detail="No effective commission rule found")
    return calculate_fee_quote(rule, payload.amount_minor,
                               payload.estimated_provider_cost_minor)
