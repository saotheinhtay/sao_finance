"""PostgreSQL integration test for settlement match and dual-control approval."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from sqlalchemy import select
from fastapi.testclient import TestClient
from app.db.session import SessionLocal
from app.core.tenant import set_tenant_context
from app.main import app
from app.core.security import create_access_token
from app.models.identity import Organization, OrganizationType, User, Membership, MembershipRole, Branch
from app.models.merchant import Merchant, MerchantStatus
from app.models.payment_intent import PaymentIntent, PaymentIntentStatus
from app.models.provider import PaymentAttempt, ProviderAttemptStatus, ProviderCode
from app.models.settlement import SettlementBatch, SettlementBatchStatus
from app.models.ledger import LedgerAccount, LedgerAccountType, JournalEntry
from app.models.member import Member
from app.models.loyalty import LoyaltyProgram, PointTransaction, PointTransactionType

client = TestClient(app)


def setup_settlement_case():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        org = Organization(organization_type=OrganizationType.PARTNER,
                           name="Settlement Partner", code=f"SET-{suffix.upper()}")
        importer = User(email=f"import-{suffix}@example.test", full_name="Importer",
                        password_hash="not-used", mfa_enabled=True)
        approver = User(email=f"approve-{suffix}@example.test", full_name="Approver",
                        password_hash="not-used", mfa_enabled=True)
        db.add_all([org, importer, approver])
        db.flush()
        set_tenant_context(db, org.id)
        db.add_all([
            Membership(user_id=importer.id, organization_id=org.id,
                       role=MembershipRole.FINANCE_DIRECTOR),
            Membership(user_id=approver.id, organization_id=org.id,
                       role=MembershipRole.FINANCE_DIRECTOR),
        ])
        branch = Branch(organization_id=org.id, name="Settlement Branch", code="MAIN")
        db.add(branch)
        db.flush()
        merchant = Merchant(organization_id=org.id, branch_id=branch.id,
                            merchant_code="SET-MERCHANT", display_name="Settlement Merchant",
                            status=MerchantStatus.ACTIVE)
        db.add(merchant)
        db.flush()
        member = Member(
            organization_id=org.id, user_id=importer.id,
            member_number=f"MEM-{suffix}", phone=None,
        )
        program = LoyaltyProgram(
            organization_id=org.id, name="Settlement Points", currency="MMK",
            earn_points_per_major_unit=1, is_active=True,
        )
        db.add_all([member, program])
        db.flush()
        intent = PaymentIntent(
            organization_id=org.id, branch_id=branch.id, merchant_id=merchant.id,
            created_by_user_id=importer.id, idempotency_key=f"intent-{suffix}",
            subtotal_minor=50000, discount_minor=0, amount_minor=50000, currency="MMK", member_id=member.id,
            status=PaymentIntentStatus.SUCCEEDED,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        db.add(intent)
        db.flush()
        attempt = PaymentAttempt(
            organization_id=org.id, payment_intent_id=intent.id,
            provider=ProviderCode.MOCK, provider_reference=f"provider-{suffix}",
            attempt_number=1, idempotency_key=f"attempt-{suffix}",
            status=ProviderAttemptStatus.SUCCEEDED,
        )
        db.add(attempt)
        cash = LedgerAccount(
            organization_id=org.id, code="CASH", name="Settlement Cash",
            account_type=LedgerAccountType.ASSET, currency="MMK",
        )
        payable = LedgerAccount(
            organization_id=org.id, code="MERCHANT-PAYABLE", name="Merchant Payable",
            account_type=LedgerAccountType.LIABILITY, currency="MMK",
        )
        db.add_all([cash, payable])
        db.commit()
        return org.id, importer.id, approver.id, attempt.id, f"provider-{suffix}", cash.id, payable.id


def test_settlement_import_match_and_separate_approver():
    org_id, importer_id, approver_id, attempt_id, provider_ref, cash_id, payable_id = setup_settlement_case()
    importer_token = create_access_token(importer_id)
    approver_token = create_access_token(approver_id)
    statement_ref = f"statement-{uuid4().hex}"
    payload = {
        "provider": "mock",
        "statement_reference": statement_ref,
        "currency": "MMK",
        "statement_date": datetime.now(timezone.utc).isoformat(),
        "lines": [{"provider_reference": provider_ref, "amount_minor": 50000}],
    }
    imported = client.post(
        f"/api/v1/organizations/{org_id}/settlements/batches",
        json=payload,
        headers={"Authorization": f"Bearer {importer_token}"},
    )
    assert imported.status_code == 201
    batch_id = imported.json()["id"]
    assert imported.json()["status"] == "matched"
    assert imported.json()["lines"][0]["status"] == "matched"

    approved = client.post(
        f"/api/v1/organizations/{org_id}/settlements/batches/{batch_id}/approve",
        json={"cash_account_id": str(cash_id), "merchant_payable_account_id": str(payable_id)},
        headers={"Authorization": f"Bearer {approver_token}"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    with SessionLocal() as db:
        set_tenant_context(db, org_id)
        attempt = db.get(PaymentAttempt, attempt_id)
        batch = db.get(SettlementBatch, UUID(batch_id))
        assert attempt.status == ProviderAttemptStatus.SETTLED
        assert batch.status == SettlementBatchStatus.APPROVED
        assert batch.journal_entry_id is not None
        journal = db.get(JournalEntry, batch.journal_entry_id)
        assert journal is not None
        earned = db.scalar(select(PointTransaction).where(
            PointTransaction.organization_id == org_id,
            PointTransaction.transaction_type == PointTransactionType.EARN,
        ))
        assert earned is not None
        assert earned.points_delta == 50000


def test_concurrent_settlement_approval_posts_once():
    """Concurrent approvers serialize on the batch and create one journal."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    org_id, importer_id, approver_id, attempt_id, provider_ref, cash_id, payable_id = setup_settlement_case()
    importer_token = create_access_token(importer_id)
    approver_token = create_access_token(approver_id)
    statement_ref = f"concurrent-statement-{uuid4().hex}"
    imported = client.post(
        f"/api/v1/organizations/{org_id}/settlements/batches",
        json={
            "provider": "mock",
            "statement_reference": statement_ref,
            "currency": "MMK",
            "statement_date": datetime.now(timezone.utc).isoformat(),
            "lines": [{"provider_reference": provider_ref, "amount_minor": 50000}],
        },
        headers={"Authorization": f"Bearer {importer_token}"},
    )
    assert imported.status_code == 201
    batch_id = imported.json()["id"]
    payload = {"cash_account_id": str(cash_id), "merchant_payable_account_id": str(payable_id)}
    barrier = Barrier(2)

    def approve():
        barrier.wait(timeout=10)
        return client.post(
            f"/api/v1/organizations/{org_id}/settlements/batches/{batch_id}/approve",
            json=payload,
            headers={"Authorization": f"Bearer {approver_token}"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: approve(), range(2)))

    assert all(response.status_code == 200 for response in responses)
    assert all(response.json()["status"] == "approved" for response in responses)
    with SessionLocal() as db:
        set_tenant_context(db, org_id)
        batch = db.get(SettlementBatch, UUID(batch_id))
        assert batch.status == SettlementBatchStatus.APPROVED
        assert batch.journal_entry_id is not None
        journals = db.query(JournalEntry).filter(
            JournalEntry.organization_id == org_id,
            JournalEntry.reference_type == "settlement_batch",
            JournalEntry.reference_id == batch_id,
        ).all()
        assert len(journals) == 1
        attempt = db.get(PaymentAttempt, attempt_id)
        assert attempt.status == ProviderAttemptStatus.SETTLED
