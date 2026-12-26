from app.providers.base import PaymentRequest
from app.providers.mock import MockPaymentProvider
from app.providers.registry import get_payment_provider


def test_mock_adapter_contract_returns_pending_non_live_request():
    adapter = get_payment_provider("mock")
    request = PaymentRequest(
        intent_id="intent-contract-001",
        amount_minor=12500,
        currency="MMK",
        description="contract test",
    )

    result = adapter.create_payment(request)

    assert adapter.provider_code == "mock"
    assert adapter.capabilities.live_enabled is False
    assert result.status == "pending"
    assert result.provider_reference.startswith("mock_")
    assert result.checkout_url is None
    assert result.qr_payload == "SAO-MOCK:intent-contract-001:12500:MMK"


def test_mock_adapter_generates_unique_provider_references():
    adapter = MockPaymentProvider()
    request = PaymentRequest(
        intent_id="intent-contract-002",
        amount_minor=100,
        currency="THB",
        description="contract test",
    )

    first = adapter.create_payment(request)
    second = adapter.create_payment(request)

    assert first.provider_reference != second.provider_reference


def test_live_provider_adapters_fail_closed_until_onboarded():
    from app.providers.registry import get_payment_provider
    import pytest

    for provider in ("mmpay", "promptpay"):
        with pytest.raises(NotImplementedError):
            get_payment_provider(provider)
