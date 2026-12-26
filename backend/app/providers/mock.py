"""Deterministic local adapter; it never contacts a payment network."""
from uuid import uuid4
from app.providers.base import PaymentRequest, PaymentResult


class MockPaymentProvider:
    provider_code = "mock"

    def create_payment(self, request: PaymentRequest) -> PaymentResult:
        return PaymentResult(
            provider_reference=f"mock_{uuid4().hex}",
            status="pending",
            checkout_url=None,
            qr_payload=f"SAO-MOCK:{request.intent_id}:{request.amount_minor}:{request.currency}",
        )
