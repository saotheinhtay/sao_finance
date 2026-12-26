"""Invitation workflow tests for branch staff and member onboarding."""
from uuid import UUID, uuid4
from fastapi.testclient import TestClient
from app.main import app
from app.db.session import SessionLocal
from app.core.security import create_access_token
from app.core.tenant import set_tenant_context
from app.models.identity import Organization, OrganizationType, User, Membership, MembershipRole, Branch
from app.models.member import Member

client = TestClient(app)


def setup_invitation_case():
    suffix = uuid4().hex[:10]
    with SessionLocal() as db:
        org = Organization(organization_type=OrganizationType.PARTNER,
                           name="Invitation Partner", code=f"INV-{suffix.upper()}")
        admin = User(email=f"partner-admin-{suffix}@example.com",
                     full_name="Partner Admin", password_hash="unused", mfa_enabled=True)
        cashier = User(email=f"cashier-{suffix}@example.com",
                       full_name="Invited Cashier", password_hash="unused", mfa_enabled=True)
        member = User(email=f"member-{suffix}@example.com",
                      full_name="Invited Member", password_hash="unused")
        db.add_all([org, admin, cashier, member])
        db.flush()
        set_tenant_context(db, org.id)
        branch = Branch(organization_id=org.id, name="Invite Branch", code="MAIN")
        db.add(branch)
        db.flush()
        db.add(Membership(user_id=admin.id, organization_id=org.id,
                          role=MembershipRole.PARTNER_ADMIN))
        db.commit()
        return org.id, admin.id, cashier.id, member.id, branch.id, cashier.email, member.email


def test_partner_invites_cashier_and_member_with_one_time_acceptance():
    org_id, admin_id, cashier_id, member_user_id, branch_id, cashier_email, member_email = setup_invitation_case()
    admin_token = create_access_token(admin_id)
    cashier_token = create_access_token(cashier_id)
    member_token = create_access_token(member_user_id)

    cashier_invite = client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        json={"email": cashier_email, "role": "cashier", "branch_id": str(branch_id)},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert cashier_invite.status_code == 201
    cashier_accept = client.post(
        f"/api/v1/organizations/{org_id}/invitations/accept",
        json={"token": cashier_invite.json()["invitation_token"]},
        headers={"Authorization": f"Bearer {cashier_token}"},
    )
    assert cashier_accept.status_code == 200
    assert cashier_accept.json()["role"] == "cashier"
    assert cashier_accept.json()["branch_id"] == str(branch_id)

    replay = client.post(
        f"/api/v1/organizations/{org_id}/invitations/accept",
        json={"token": cashier_invite.json()["invitation_token"]},
        headers={"Authorization": f"Bearer {cashier_token}"},
    )
    assert replay.status_code == 409

    member_invite = client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        json={"email": member_email, "role": "member"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert member_invite.status_code == 201
    member_accept = client.post(
        f"/api/v1/organizations/{org_id}/invitations/accept",
        json={"token": member_invite.json()["invitation_token"]},
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert member_accept.status_code == 200
    assert member_accept.json()["member_id"] is not None

    forbidden = client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        json={"email": f"privileged-{uuid4().hex[:8]}@example.com", "role": "partner_admin"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert forbidden.status_code == 403

    with SessionLocal() as db:
        set_tenant_context(db, org_id)
        member = db.get(Member, UUID(member_accept.json()["member_id"]))
        assert member is not None


def test_concurrent_invitation_acceptance_is_one_time():
    """Two simultaneous accepts must produce exactly one membership."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    org_id, admin_id, cashier_id, _, branch_id, cashier_email, _ = setup_invitation_case()
    admin_token = create_access_token(admin_id)
    cashier_token = create_access_token(cashier_id)
    created = client.post(
        f"/api/v1/organizations/{org_id}/invitations",
        json={"email": cashier_email, "role": "cashier", "branch_id": str(branch_id)},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert created.status_code == 201
    token = created.json()["invitation_token"]
    barrier = Barrier(2)

    def accept():
        barrier.wait(timeout=10)
        return client.post(
            f"/api/v1/organizations/{org_id}/invitations/accept",
            json={"token": token},
            headers={"Authorization": f"Bearer {cashier_token}"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: accept(), range(2)))

    assert sorted(response.status_code for response in responses) == [200, 409]
    with SessionLocal() as db:
        set_tenant_context(db, org_id)
        memberships = db.query(Membership).filter(
            Membership.user_id == cashier_id,
            Membership.organization_id == org_id,
            Membership.branch_id == branch_id,
        ).all()
        assert len(memberships) == 1
