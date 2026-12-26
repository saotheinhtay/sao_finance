from uuid import uuid4
import pytest
from fastapi import HTTPException
from app.models.commercial import CommissionRule
from app.services.commercial import calculate_fee_quote


def rule(**overrides):
    values = dict(
        id=uuid4(), organization_id=uuid4(), service_code="POS_PAYMENT",
        currency="MMK", version=1, merchant_fee_bps=150,
        merchant_fixed_fee_minor=100, customer_fee_bps=0,
        customer_fixed_fee_minor=0, partner_share_bps=2000,
        partner_fixed_fee_minor=50,
    )
    values.update(overrides)
    return CommissionRule(**values)


def test_hybrid_fee_quote_calculation_uses_integer_minor_units():
    quote = calculate_fee_quote(rule(), 100000, 200)
    assert quote["merchant_fee_minor"] == 1600
    assert quote["customer_fee_minor"] == 0
    assert quote["partner_commission_minor"] == 370
    assert quote["gross_platform_revenue_minor"] == 1230
    assert quote["estimated_net_margin_minor"] == 1030
    assert quote["negative_margin"] is False


def test_customer_fee_is_zero_by_default():
    quote = calculate_fee_quote(rule(customer_fee_bps=0, customer_fixed_fee_minor=0), 100000, 0)
    assert quote["customer_fee_minor"] == 0


def test_partner_commission_cannot_exceed_collected_fees():
    with pytest.raises(HTTPException) as exc:
        calculate_fee_quote(rule(partner_share_bps=10000, partner_fixed_fee_minor=1), 100000, 0)
    assert exc.value.status_code == 422


def test_provider_cost_can_produce_negative_margin_warning():
    quote = calculate_fee_quote(rule(), 100000, 5000)
    assert quote["negative_margin"] is True
    assert quote["estimated_net_margin_minor"] < 0
