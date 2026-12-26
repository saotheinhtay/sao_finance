"""Deterministic local adapter; it never contacts a payment network."""
from uuid import uuid4
from app.providers.base import PaymentRequest, PaymentResult, ProviderCapabilities


class MockPaymentProvider:
    provider_code = "mock"
    capabilities = ProviderCapabilities(
        payment_acceptance=True, transfers=False, cash_in=False, cash_out=False,
        refunds=False, settlement_reports=False, live_enabled=False,
        integration_status="sandbox_only",
    )

    def create_payment(self, request: PaymentRequest) -> PaymentResult:
        return PaymentResult(
            provider_reference=f"mock_{uuid4().hex}",
            status="pending",
            checkout_url=None,
            qr_payload=f"SAO-MOCK:{request.intent_id}:{request.amount_minor}:{request.currency}",
        )
