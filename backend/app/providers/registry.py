from app.providers.base import PaymentProviderAdapter
from app.providers.mock import MockPaymentProvider


def get_payment_provider(provider_code: str) -> PaymentProviderAdapter:
    if provider_code == "mock":
        return MockPaymentProvider()
    if provider_code in {"mmpay", "promptpay"}:
        raise NotImplementedError(
            f"{provider_code} adapter requires approved provider API documentation, credentials, and onboarding"
        )
    raise ValueError("Unsupported payment provider")
