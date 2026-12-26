"""Non-cash loyalty programs, member point balances, and reward vouchers."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.api.organizations import require_branch_role, require_org_role
from app.db.session import get_db
from app.core.tenant import set_tenant_context
from app.models.identity import AuditEvent, MembershipRole, User
from app.models.member import Member, MemberStatus
from app.models.payment_intent import PaymentIntent, PaymentIntentStatus
from app.models.loyalty import (
    LoyaltyProgram, LoyaltyTier, PointTransaction, PointTransactionType,
    RewardDefinition, RewardRedemption, RewardRedemptionStatus,
)
from app.schemas.loyalty import (
    LoyaltyProgramCreate, LoyaltyTierCreate, RewardDefinitionCreate, RewardRedeemCreate, VoucherApplyRequest,
)

router = APIRouter(prefix="/organizations", tags=["loyalty"])


@router.post("/{organization_id}/loyalty/programs", status_code=status.HTTP_201_CREATED)
def create_loyalty_program(organization_id: UUID, payload: LoyaltyProgramCreate,
                           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    program = LoyaltyProgram(
        organization_id=organization_id, name=payload.name.strip(),
        currency=payload.currency, earn_points_per_major_unit=payload.earn_points_per_major_unit,
        is_active=True,
    )
    db.add(program)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="loyalty.program.create", resource_type="loyalty_program",
                          resource_id=str(program.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A loyalty program already exists for this currency")
    return {"id": str(program.id), "name": program.name, "currency": program.currency,
            "earn_points_per_major_unit": program.earn_points_per_major_unit}


@router.post("/{organization_id}/loyalty/tiers", status_code=status.HTTP_201_CREATED)
def create_loyalty_tier(organization_id: UUID, payload: LoyaltyTierCreate,
                        db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    program = db.scalar(select(LoyaltyProgram).where(
        LoyaltyProgram.id == payload.program_id,
        LoyaltyProgram.organization_id == organization_id,
        LoyaltyProgram.is_active.is_(True),
    ))
    if not program:
        raise HTTPException(status_code=404, detail="Loyalty program not found")
    tier = LoyaltyTier(
        program_id=program.id, code=payload.code.upper(), name=payload.name.strip(),
        min_lifetime_points=payload.min_lifetime_points, discount_bps=payload.discount_bps,
    )
    db.add(tier)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="loyalty.tier.create", resource_type="loyalty_tier",
                          resource_id=str(tier.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Tier code already exists in this program")
    return {"id": str(tier.id), "program_id": str(program.id), "code": tier.code,
            "name": tier.name, "min_lifetime_points": tier.min_lifetime_points,
            "discount_bps": tier.discount_bps}


@router.post("/{organization_id}/loyalty/rewards", status_code=status.HTTP_201_CREATED)
def create_reward(organization_id: UUID, payload: RewardDefinitionCreate,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    program = db.scalar(select(LoyaltyProgram).where(
        LoyaltyProgram.id == payload.program_id,
        LoyaltyProgram.organization_id == organization_id,
        LoyaltyProgram.is_active.is_(True),
    ))
    if not program:
        raise HTTPException(status_code=404, detail="Loyalty program not found")
    reward = RewardDefinition(
        program_id=program.id, code=payload.code.upper(), name=payload.name.strip(),
        description=payload.description, points_cost=payload.points_cost,
        discount_bps=payload.discount_bps, max_discount_minor=payload.max_discount_minor,
        is_active=True,
    )
    db.add(reward)
    try:
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="loyalty.reward.create", resource_type="reward_definition",
                          resource_id=str(reward.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Reward code already exists in this program")
    return {"id": str(reward.id), "program_id": str(program.id), "code": reward.code,
            "name": reward.name, "points_cost": reward.points_cost,
            "discount_bps": reward.discount_bps,
            "max_discount_minor": reward.max_discount_minor}


@router.get("/{organization_id}/loyalty/programs")
def list_loyalty_programs(organization_id: UUID, db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    require_org_role(db, user, organization_id, {MembershipRole.PARTNER_ADMIN})
    programs = db.scalars(select(LoyaltyProgram).where(
        LoyaltyProgram.organization_id == organization_id
    ).order_by(LoyaltyProgram.currency)).all()
    return [{"id": str(program.id), "name": program.name,
             "currency": program.currency,
             "earn_points_per_major_unit": program.earn_points_per_major_unit,
             "is_active": program.is_active} for program in programs]


@router.get("/{organization_id}/loyalty/me")
def my_loyalty(organization_id: UUID, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    set_tenant_context(db, organization_id)
    member = db.scalar(select(Member).where(
        Member.organization_id == organization_id,
        Member.user_id == user.id,
        Member.status == MemberStatus.ACTIVE,
    ))
    if not member:
        raise HTTPException(status_code=404, detail="Active member profile not found")
    programs = db.scalars(select(LoyaltyProgram).where(
        LoyaltyProgram.organization_id == organization_id,
        LoyaltyProgram.is_active.is_(True),
    ).order_by(LoyaltyProgram.currency)).all()
    result = []
    for program in programs:
        balance = db.scalar(select(func.coalesce(func.sum(PointTransaction.points_delta), 0)).where(
            PointTransaction.member_id == member.id,
            PointTransaction.program_id == program.id,
        )) or 0
        lifetime_earned = db.scalar(select(func.coalesce(func.sum(PointTransaction.points_delta), 0)).where(
            PointTransaction.member_id == member.id,
            PointTransaction.program_id == program.id,
            PointTransaction.transaction_type == PointTransactionType.EARN,
        )) or 0
        tier = db.scalar(select(LoyaltyTier).where(
            LoyaltyTier.program_id == program.id,
            LoyaltyTier.min_lifetime_points <= lifetime_earned,
        ).order_by(LoyaltyTier.min_lifetime_points.desc()).limit(1))
        result.append({
            "program_id": str(program.id), "currency": program.currency,
            "points_balance": int(balance), "lifetime_earned_points": int(lifetime_earned),
            "tier": {"code": tier.code, "name": tier.name,
                     "discount_bps": tier.discount_bps} if tier else None,
        })
    return {"member_id": str(member.id), "member_number": member.member_number,
            "programs": result}


@router.post("/{organization_id}/loyalty/redemptions", status_code=status.HTTP_201_CREATED)
def redeem_reward(organization_id: UUID, payload: RewardRedeemCreate,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    set_tenant_context(db, organization_id)
    member = db.scalar(select(Member).where(
        Member.organization_id == organization_id,
        Member.user_id == user.id,
        Member.status == MemberStatus.ACTIVE,
    ).with_for_update())
    if not member:
        raise HTTPException(status_code=404, detail="Active member profile not found")
    existing_tx = db.scalar(select(PointTransaction).where(
        PointTransaction.organization_id == organization_id,
        PointTransaction.idempotency_key == payload.idempotency_key,
    ))
    if existing_tx:
        redemption = db.scalar(select(RewardRedemption).where(
            RewardRedemption.point_transaction_id == existing_tx.id
        ))
        if redemption:
            return {"id": str(redemption.id), "voucher_code": redemption.voucher_code,
                    "status": redemption.status.value, "points_spent": redemption.points_spent}
        raise HTTPException(status_code=409, detail="Idempotency key was already used")

    program = db.scalar(select(LoyaltyProgram).where(
        LoyaltyProgram.id == payload.program_id,
        LoyaltyProgram.organization_id == organization_id,
        LoyaltyProgram.is_active.is_(True),
    ))
    reward = db.scalar(select(RewardDefinition).where(
        RewardDefinition.id == payload.reward_id,
        RewardDefinition.program_id == payload.program_id,
        RewardDefinition.is_active.is_(True),
    ))
    if not program or not reward:
        raise HTTPException(status_code=404, detail="Active reward or loyalty program not found")
    balance = db.scalar(select(func.coalesce(func.sum(PointTransaction.points_delta), 0)).where(
        PointTransaction.member_id == member.id,
        PointTransaction.program_id == program.id,
    )) or 0
    if balance < reward.points_cost:
        raise HTTPException(status_code=409, detail="Insufficient loyalty points")
    transaction = PointTransaction(
        organization_id=organization_id, program_id=program.id, member_id=member.id,
        transaction_type=PointTransactionType.REDEEM, points_delta=-reward.points_cost,
        source_type="reward_redemption", source_id=str(reward.id),
        idempotency_key=payload.idempotency_key, created_by_user_id=user.id,
    )
    db.add(transaction)
    try:
        db.flush()
        redemption = RewardRedemption(
            organization_id=organization_id, program_id=program.id,
            member_id=member.id, reward_id=reward.id,
            point_transaction_id=transaction.id,
            points_spent=reward.points_cost,
            voucher_code="SAO-" + uuid4().hex[:20].upper(),
            status=RewardRedemptionStatus.ISSUED,
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        )
        db.add(redemption)
        db.flush()
        db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                          action="loyalty.reward.redeem", resource_type="reward_redemption",
                          resource_id=str(redemption.id)))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Reward redemption conflicts with an existing request")
    return {"id": str(redemption.id), "voucher_code": redemption.voucher_code,
            "status": redemption.status.value, "points_spent": reward.points_cost,
            "discount_bps": reward.discount_bps,
            "max_discount_minor": reward.max_discount_minor,
            "expires_at": redemption.expires_at.isoformat()}


@router.post("/{organization_id}/branches/{branch_id}/loyalty/vouchers/{voucher_code}/redeem")
def redeem_voucher_at_pos(organization_id: UUID, branch_id: UUID, voucher_code: str,
                          payload: VoucherApplyRequest,
                          db: Session = Depends(get_db),
                          user: User = Depends(get_current_user)):
    require_branch_role(
        db, user, organization_id, branch_id,
        {MembershipRole.CASHIER, MembershipRole.BRANCH_MANAGER},
    )
    intent = db.scalar(select(PaymentIntent).where(
        PaymentIntent.id == payload.payment_intent_id,
        PaymentIntent.organization_id == organization_id,
        PaymentIntent.branch_id == branch_id,
    ).with_for_update())
    if not intent:
        raise HTTPException(status_code=404, detail="Payment intent not found in this branch")
    voucher = db.scalar(select(RewardRedemption).where(
        RewardRedemption.organization_id == organization_id,
        RewardRedemption.voucher_code == voucher_code,
    ).with_for_update())
    if not voucher:
        raise HTTPException(status_code=404, detail="Reward voucher not found")
    if voucher.status == RewardRedemptionStatus.REDEEMED:
        if voucher.applied_to_payment_intent_id == intent.id:
            return {"voucher_code": voucher.voucher_code, "status": voucher.status.value,
                    "discount_minor": voucher.discount_minor,
                    "payment_intent_id": str(intent.id), "amount_minor": intent.amount_minor}
        raise HTTPException(status_code=409, detail="Reward voucher has already been used")
    if voucher.status != RewardRedemptionStatus.ISSUED:
        raise HTTPException(status_code=409, detail="Reward voucher is not available")
    now = datetime.now(timezone.utc)
    if voucher.expires_at <= now:
        voucher.status = RewardRedemptionStatus.EXPIRED
        db.commit()
        raise HTTPException(status_code=409, detail="Reward voucher has expired")
    if intent.member_id != voucher.member_id:
        raise HTTPException(status_code=403, detail="Voucher belongs to a different member")
    if intent.status != PaymentIntentStatus.CREATED or intent.discount_minor != 0 or intent.amount_minor != intent.subtotal_minor:
        raise HTTPException(status_code=409, detail="Voucher must be applied before payment submission")
    reward = db.get(RewardDefinition, voucher.reward_id)
    program = db.get(LoyaltyProgram, voucher.program_id)
    if not reward or not program or not program.is_active or program.currency != intent.currency:
        raise HTTPException(status_code=409, detail="Reward is not valid for this payment currency")
    discount = intent.subtotal_minor * reward.discount_bps // 10000
    if reward.max_discount_minor > 0:
        discount = min(discount, reward.max_discount_minor)
    if discount <= 0 or discount >= intent.subtotal_minor:
        raise HTTPException(status_code=409, detail="Reward does not produce a valid discount for this order")
    intent.discount_minor = discount
    intent.amount_minor = intent.subtotal_minor - discount
    voucher.status = RewardRedemptionStatus.REDEEMED
    voucher.applied_to_payment_intent_id = intent.id
    voucher.discount_minor = discount
    voucher.redeemed_at = now
    db.add(AuditEvent(actor_user_id=user.id, organization_id=organization_id,
                      action="loyalty.voucher.apply_at_pos",
                      resource_type="reward_redemption", resource_id=str(voucher.id)))
    db.commit()
    return {"voucher_code": voucher.voucher_code, "status": voucher.status.value,
            "discount_minor": discount, "subtotal_minor": intent.subtotal_minor,
            "amount_minor": intent.amount_minor, "payment_intent_id": str(intent.id)}
