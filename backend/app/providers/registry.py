from app.providers.base import PaymentProviderAdapter, ProviderCapabilities
from app.providers.mock import MockPaymentProvider


def get_payment_provider(provider_code: str) -> PaymentProviderAdapter:
    if provider_code == "mock":
        return MockPaymentProvider()
    if provider_code in {"mmpay", "promptpay"}:
        raise NotImplementedError(
            f"{provider_code} adapter requires approved provider API documentation, credentials, and onboarding"
        )
    raise ValueError("Unsupported payment provider")


def get_provider_capabilities() -> list[dict]:
    mock = MockPaymentProvider.capabilities
    unverified = ProviderCapabilities(
        payment_acceptance=None, transfers=None, cash_in=None, cash_out=None,
        refunds=None, settlement_reports=None, live_enabled=False,
        integration_status="pending_provider_specifications",
    )
    entries = [
        ("mock", mock),
        ("mmpay", unverified),
        ("promptpay", unverified),
    ]
    return [
        {
            "provider": code,
            "payment_acceptance": capability.payment_acceptance,
            "transfers": capability.transfers,
            "cash_in": capability.cash_in,
            "cash_out": capability.cash_out,
            "refunds": capability.refunds,
            "settlement_reports": capability.settlement_reports,
            "live_enabled": capability.live_enabled,
            "integration_status": capability.integration_status,
        }
        for code, capability in entries
    ]
