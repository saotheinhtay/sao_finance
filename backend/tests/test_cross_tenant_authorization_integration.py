"""PostgreSQL integration tests for cross-tenant API authorization."""
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.organizations import require_branch_role, require_org_role
from app.api.members import list_members
from app.api.merchants import list_merchants
from app.api.ledger import list_ledger_accounts
from datetime import datetime, timedelta, timezone
from app.api.payment_intents import list_payment_intents
from app.api.providers import create_payment_attempt
from app.api.ledger import list_journal_entries, reverse_journal_entry
from app.models.merchant import Merchant, MerchantStatus
from app.models.payment_intent import PaymentIntent, PaymentIntentStatus
from app.models.ledger import JournalEntry, JournalLine, LedgerAccount, LedgerAccountType
from app.schemas.provider import PaymentAttemptCreate
from app.schemas.ledger import JournalReverse
from app.api.commercial import list_commission_rules, get_partner_subscription
from app.api.invitations import list_invitations
from app.api.loyalty import list_loyalty_programs
from app.api.settlements import list_settlement_batches
from app.core.tenant import set_tenant_context
from app.db.session import SessionLocal
from app.models.identity import (
    Branch, Membership, MembershipRole, Organization, OrganizationType, User,
)


def make_tenant_access_fixture():
    suffix = uuid4().hex[:10].upper()
    with SessionLocal() as db:
        org_a = Organization(
            organization_type=OrganizationType.PARTNER,
            name=f"Authorization Partner A {suffix}",
            code=f"AUTH-A-{suffix}",
        )
        org_b = Organization(
            organization_type=OrganizationType.PARTNER,
            name=f"Authorization Partner B {suffix}",
            code=f"AUTH-B-{suffix}",
        )
        user = User(
            email=f"tenant-auth-{suffix.lower()}@example.test",
            full_name="Tenant Authorization Test",
            password_hash="unused",
        )
        db.add_all([org_a, org_b, user])
        db.flush()

        set_tenant_context(db, org_a.id)
        branch_a = Branch(
            organization_id=org_a.id, name="Partner A Branch",
            code=f"BA-{suffix}",
        )
        db.add(branch_a)
        db.flush()
        db.add_all([
            Membership(
                user_id=user.id, organization_id=org_a.id,
                branch_id=None, role=MembershipRole.PARTNER_ADMIN,
            ),
            Membership(
                user_id=user.id, organization_id=org_a.id,
                branch_id=branch_a.id, role=MembershipRole.CASHIER,
            ),
        ])
        db.commit()
        return org_a.id, org_b.id, branch_a.id, user.id


def test_partner_admin_cannot_access_another_partner_tenant():
    org_a_id, org_b_id, _, user_id = make_tenant_access_fixture()
    with SessionLocal() as db:
        set_tenant_context(db, org_a_id)
        user = db.get(User, user_id)
        allowed = require_org_role(
            db, user, org_a_id, {MembershipRole.PARTNER_ADMIN}
        )
        assert allowed.organization_id == org_a_id

        with pytest.raises(HTTPException) as exc:
            require_org_role(
                db, user, org_b_id, {MembershipRole.PARTNER_ADMIN}
            )
        assert exc.value.status_code == 403


def test_branch_cashier_cannot_access_a_different_tenant_branch():
    org_a_id, org_b_id, branch_a_id, user_id = make_tenant_access_fixture()
    with SessionLocal() as db:
        set_tenant_context(db, org_a_id)
        user = db.get(User, user_id)
        allowed = require_branch_role(
            db, user, org_a_id, branch_a_id, {MembershipRole.CASHIER}
        )
        assert allowed.branch_id == branch_a_id

        with pytest.raises(HTTPException) as exc:
            require_branch_role(
                db, user, org_b_id, branch_a_id, {MembershipRole.CASHIER}
            )
        assert exc.value.status_code == 404


def test_branch_only_cashier_cannot_use_partner_admin_member_directory():
    org_a_id, _, _, user_id = make_tenant_access_fixture()
    with SessionLocal() as db:
        set_tenant_context(db, org_a_id)
        user = db.get(User, user_id)
        # Remove the organization-level grant; retain only branch cashier access.
        set_tenant_context(db, org_a_id)
        membership = db.query(Membership).filter(
            Membership.user_id == user_id,
            Membership.organization_id == org_a_id,
            Membership.branch_id.is_(None),
        ).one()
        db.delete(membership)
        db.commit()

        with pytest.raises(HTTPException) as exc:
            list_members(org_a_id, db=db, user=user)
        assert exc.value.status_code == 403


def test_financial_and_merchant_directories_deny_foreign_tenant_user():
    org_a_id, org_b_id, _, user_id = make_tenant_access_fixture()
    with SessionLocal() as db:
        set_tenant_context(db, org_a_id)
        user = db.get(User, user_id)
        with pytest.raises(HTTPException) as members_exc:
            list_members(org_b_id, db=db, user=user)
        assert members_exc.value.status_code == 403

        with pytest.raises(HTTPException) as merchants_exc:
            list_merchants(org_b_id, db=db, user=user)
        assert merchants_exc.value.status_code == 403

        with pytest.raises(HTTPException) as ledger_exc:
            list_ledger_accounts(org_b_id, db=db, user=user)
        assert ledger_exc.value.status_code == 403

def test_commercial_settlement_loyalty_and_invitation_apis_deny_foreign_tenant():
    org_a_id, org_b_id, _, user_id = make_tenant_access_fixture()
    with SessionLocal() as db:
        set_tenant_context(db, org_a_id)
        user = db.get(User, user_id)

        protected_calls = [
            lambda: list_commission_rules(org_b_id, db=db, user=user),
            lambda: get_partner_subscription(org_b_id, db=db, user=user),
            lambda: list_settlement_batches(org_b_id, db=db, user=user),
            lambda: list_loyalty_programs(org_b_id, db=db, user=user),
            lambda: list_invitations(org_b_id, db=db, user=user),
        ]
        for call in protected_calls:
            with pytest.raises(HTTPException) as exc:
                call()
            assert exc.value.status_code == 403
def test_payment_provider_and_journal_routes_reject_foreign_tenant_resources():
    org_a_id, org_b_id, branch_a_id, user_id = make_tenant_access_fixture()
    foreign_intent_id = uuid4()
    foreign_entry_id = uuid4()

    with SessionLocal() as db:
        set_tenant_context(db, org_b_id)
        branch_b = Branch(
            organization_id=org_b_id, name="Foreign Branch",
            code=f"FB-{uuid4().hex[:8].upper()}",
        )
        db.add(branch_b)
        db.flush()
        merchant_b = Merchant(
            organization_id=org_b_id, branch_id=branch_b.id,
            merchant_code=f"FM-{uuid4().hex[:8].upper()}",
            display_name="Foreign Merchant", status=MerchantStatus.ACTIVE,
        )
        db.add(merchant_b)
        db.flush()
        db.add(PaymentIntent(
            id=foreign_intent_id, organization_id=org_b_id,
            branch_id=branch_b.id, merchant_id=merchant_b.id,
            created_by_user_id=user_id, idempotency_key=f"foreign-{uuid4().hex}",
            subtotal_minor=1000, discount_minor=0, amount_minor=1000,
            currency="MMK", status=PaymentIntentStatus.CREATED,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        ))
        debit_account = LedgerAccount(
            organization_id=org_b_id, code=f"TEST-CASH-{uuid4().hex[:8]}",
            name="Foreign test cash", account_type=LedgerAccountType.ASSET,
            currency="MMK",
        )
        credit_account = LedgerAccount(
            organization_id=org_b_id, code=f"TEST-REV-{uuid4().hex[:8]}",
            name="Foreign test revenue", account_type=LedgerAccountType.REVENUE,
            currency="MMK",
        )
        db.add_all([debit_account, credit_account])
        db.flush()
        foreign_entry = JournalEntry(
            id=foreign_entry_id, organization_id=org_b_id,
            currency="MMK", idempotency_key=f"foreign-{uuid4().hex}",
            request_hash="a" * 64, description="Foreign tenant test entry",
            created_by_user_id=user_id,
        )
        db.add(foreign_entry)
        db.flush()
        db.add_all([
            JournalLine(
                journal_entry_id=foreign_entry_id, account_id=debit_account.id,
                line_number=1, debit_minor=1000, credit_minor=0,
            ),
            JournalLine(
                journal_entry_id=foreign_entry_id, account_id=credit_account.id,
                line_number=2, debit_minor=0, credit_minor=1000,
            ),
        ])
        db.commit()

    with SessionLocal() as db:
        set_tenant_context(db, org_a_id)
        user = db.get(User, user_id)

        with pytest.raises(HTTPException) as payment_exc:
            list_payment_intents(org_b_id, branch_a_id, db=db, user=user)
        assert payment_exc.value.status_code in {403, 404}

        with pytest.raises(HTTPException) as provider_exc:
            create_payment_attempt(
                org_a_id, foreign_intent_id,
                PaymentAttemptCreate(
                    provider="mock",
                    idempotency_key=f"foreign-attempt-{uuid4().hex}",
                ),
                db=db, user=user,
            )
        assert provider_exc.value.status_code == 404

        with pytest.raises(HTTPException) as journal_exc:
            reverse_journal_entry(
                org_a_id, foreign_entry_id,
                JournalReverse(idempotency_key=f"foreign-reversal-{uuid4().hex}"),
                db=db, user=user,
            )
        assert journal_exc.value.status_code == 404

        with pytest.raises(HTTPException) as journal_list_exc:
            list_journal_entries(org_b_id, db=db, user=user)
        assert journal_list_exc.value.status_code == 403

