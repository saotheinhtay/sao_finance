"""Loyalty integration test: settlement-earned points redeem into POS-only vouchers."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from fastapi.testclient import TestClient
from app.db.session import SessionLocal
from app.main import app
from app.core.security import create_access_token
from app.models.identity import Organization, OrganizationType, User, Membership, MembershipRole, Branch
from app.models.member import Member
from app.models.merchant import Merchant, MerchantStatus
from app.models.payment_intent import PaymentIntent, PaymentIntentStatus
from app.models.loyalty import (
    LoyaltyProgram, LoyaltyTier, PointTransaction, PointTransactionType,
    RewardDefinition, RewardRedemption,
)

client = TestClient(app)


def setup_loyalty_case():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        org = Organization(organization_type=OrganizationType.PARTNER,
                           name="Loyalty Partner", code=f"LOY-{suffix.upper()}")
        member_user = User(email=f"member-{suffix}@example.test",
                           full_name="Loyalty Member", password_hash="not-used")
        cashier = User(email=f"cashier-{suffix}@example.test",
                       full_name="Loyalty Cashier", password_hash="not-used")
        db.add_all([org, member_user, cashier])
        db.flush()
        branch = Branch(organization_id=org.id, name="Loyalty Branch", code="MAIN")
        db.add(branch)
        db.flush()
        db.add(Membership(user_id=cashier.id, organization_id=org.id,
                          branch_id=branch.id, role=MembershipRole.CASHIER))
        merchant = Merchant(organization_id=org.id, branch_id=branch.id,
                            merchant_code="LOYALTY-MERCHANT",
                            display_name="Loyalty Merchant", status=MerchantStatus.ACTIVE)
        db.add(merchant)
        db.flush()
        member = Member(organization_id=org.id, user_id=member_user.id,
                        member_number=f"LOY-{suffix}")
        program = LoyaltyProgram(organization_id=org.id, name="SAO Rewards",
                                 currency="MMK", earn_points_per_major_unit=1)
        db.add_all([member, program])
        db.flush()
        tier = LoyaltyTier(program_id=program.id, code="GOLD", name="Gold",
                           min_lifetime_points=500, discount_bps=500)
        reward = RewardDefinition(program_id=program.id, code="SAVE10",
                                  name="Ten Percent Reward", points_cost=200,
                                  discount_bps=1000, max_discount_minor=500,
                                  is_active=True)
        db.add_all([tier, reward])
        db.flush()
        db.add(PointTransaction(
            organization_id=org.id, program_id=program.id, member_id=member.id,
            transaction_type=PointTransactionType.EARN, points_delta=500,
            source_type="test", source_id="initial-earn",
            idempotency_key=f"earn-{suffix}", created_by_user_id=member_user.id,
        ))
        intent = PaymentIntent(
            organization_id=org.id, branch_id=branch.id, merchant_id=merchant.id,
            member_id=member.id, created_by_user_id=cashier.id,
            idempotency_key=f"loyalty-intent-{suffix}",
            subtotal_minor=10000, discount_minor=0, amount_minor=10000,
            currency="MMK", status=PaymentIntentStatus.CREATED,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        db.add(intent)
        db.commit()
        return org.id, member_user.id, cashier.id, member.id, program.id, reward.id, intent.id


def test_member_points_tier_redemption_and_pos_discount():
    org_id, member_user_id, cashier_id, member_id, program_id, reward_id, intent_id = setup_loyalty_case()
    member_token = create_access_token(member_user_id)
    cashier_token = create_access_token(cashier_id)

    profile = client.get(
        f"/api/v1/organizations/{org_id}/loyalty/me",
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert profile.status_code == 200
    assert profile.json()["programs"][0]["points_balance"] == 500
    assert profile.json()["programs"][0]["tier"]["code"] == "GOLD"

    redeemed = client.post(
        f"/api/v1/organizations/{org_id}/loyalty/redemptions",
        json={"program_id": str(program_id), "reward_id": str(reward_id),
              "idempotency_key": f"redeem-{uuid4().hex}"},
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert redeemed.status_code == 201
    voucher_code = redeemed.json()["voucher_code"]
    assert redeemed.json()["points_spent"] == 200

    applied = client.post(
        f"/api/v1/organizations/{org_id}/branches/" +
        f"{_branch_for_intent(intent_id)}/loyalty/vouchers/{voucher_code}/redeem",
        json={"payment_intent_id": str(intent_id)},
        headers={"Authorization": f"Bearer {cashier_token}"},
    )
    assert applied.status_code == 200
    assert applied.json()["discount_minor"] == 500
    assert applied.json()["amount_minor"] == 9500

    with SessionLocal() as db:
        intent = db.get(PaymentIntent, intent_id)
        voucher = db.scalar(
            __import__("sqlalchemy").select(RewardRedemption).where(
                RewardRedemption.voucher_code == voucher_code
            )
        )
        balance = db.query(PointTransaction).filter(
            PointTransaction.member_id == member_id
        ).with_entities(__import__("sqlalchemy").func.sum(PointTransaction.points_delta)).scalar()
        assert intent.amount_minor == 9500
        assert intent.discount_minor == 500
        assert voucher.applied_to_payment_intent_id == intent_id
        assert balance == 300


def _branch_for_intent(intent_id):
    with SessionLocal() as db:
        return db.get(PaymentIntent, intent_id).branch_id
