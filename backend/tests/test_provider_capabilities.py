from app.providers.registry import get_provider_capabilities


def test_provider_capability_matrix_does_not_assume_unverified_features():
    capabilities = {item["provider"]: item for item in get_provider_capabilities()}
    assert capabilities["mock"]["payment_acceptance"] is True
    assert capabilities["mock"]["live_enabled"] is False
    for provider in ("mmpay", "promptpay"):
        assert capabilities[provider]["integration_status"] == "pending_provider_specifications"
        assert capabilities[provider]["live_enabled"] is False
        assert capabilities[provider]["transfers"] is None
        assert capabilities[provider]["cash_in"] is None
        assert capabilities[provider]["cash_out"] is None
