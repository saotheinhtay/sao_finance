# SAO Finance Release Acceptance Checklist

Use this checklist for the first deployment and every production release. A checked software item does not replace provider certification, legal approval, or operational sign-off.

## 1. Environment and deployment
- [ ] Create production secrets for JWT signing, provider webhooks, DB passwords, and any encryption keys.
- [ ] Provision a non-superuser, NOBYPASSRLS application DB role.
- [ ] Provision a separate privileged migration role.
- [ ] Configure exact CORS origins and TLS ingress.
- [ ] Restrict PostgreSQL and Redis to private networks.
- [ ] Deploy containers as non-root and verify health checks.
- [ ] Apply Alembic migrations using the migration role.
- [ ] Run the one-time Holding/HQ bootstrap and securely remove the bootstrap opt-in.
- [ ] Confirm GET /health/ready reports PostgreSQL and Redis ready.

## 2. Identity and tenant security
- [ ] Test login, refresh rotation, logout, IP rate limiting, and account lockout.
- [ ] Test partner invitation creation, secure delivery, email match, expiry, revocation, and replay rejection.
- [ ] Test branch manager and cashier branch scoping.
- [ ] Run PostgreSQL RLS integration tests as the non-superuser app role.
- [ ] Verify no API path accepts an organization or branch ID as proof of authorization.
- [ ] Complete MFA, email verification, and password recovery before production customer onboarding.

## 3. Finance and payment controls
- [ ] Verify MMK and THB are stored and posted in separate books.
- [ ] Verify journal entries balance and posted entries cannot be edited/deleted.
- [ ] Verify reversal workflows and idempotency.
- [ ] Test provider duplicate webhooks, invalid signatures, stale timestamps, and replay.
- [ ] Test settlement matching, exceptions, importer/approver separation, and journal posting.
- [ ] Verify customer fee defaults and commission rules against signed partner contracts.
- [ ] Verify loyalty points are non-cash, earned only after settlement, and discounts are capped.

## 4. Provider and regulatory release gates
- [ ] Obtain official MMPay/PromptPay merchant integration documentation.
- [ ] Confirm provider support for each intended feature (payments, refunds, transfers, cash-in, cash-out, settlement reports).
- [ ] Obtain merchant onboarding approval and production credentials.
- [ ] Complete sandbox testing and provider certification.
- [ ] Confirm settlement, chargeback, reversal, fee, and dispute procedures.
- [ ] Obtain legal/compliance approval for the exact operating model and licensed-provider arrangements.
- [ ] Enable live capability flags only after written technical, operational, and legal sign-off.

## 5. Operations and recovery
- [ ] Configure encrypted offsite backups and retention.
- [ ] Complete a staging restore drill and verify ledger totals.
- [ ] Define RPO/RTO and incident response ownership.
- [ ] Configure metrics, structured logs, alerting, and security monitoring.
- [ ] Complete load, failure-recovery, and independent penetration tests.
- [ ] Obtain pilot acceptance from SAO Holding, partner, branch, merchant, and finance users.

## Current status

The repository contains the application foundation, operational APIs, React dashboard, mock payment flow, settlement controls, loyalty, tenant RLS, and CI build/test workflows. The project is **not cleared for live money movement**: provider-specific live adapters, legal authorization, MFA/recovery, production infrastructure, and the operational checks above remain release gates.
