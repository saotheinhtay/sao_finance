"""Deterministic fee and partner-commission calculation."""
from fastapi import HTTPException
from app.models.commercial import CommissionRule


def calculate_fee_quote(rule: CommissionRule, amount_minor: int,
                        estimated_provider_cost_minor: int) -> dict:
    if amount_minor <= 0 or estimated_provider_cost_minor < 0:
        raise HTTPException(status_code=422, detail="Amounts must be positive and provider cost cannot be negative")
    merchant_fee = (amount_minor * rule.merchant_fee_bps // 10000) + rule.merchant_fixed_fee_minor
    customer_fee = (amount_minor * rule.customer_fee_bps // 10000) + rule.customer_fixed_fee_minor
    partner_commission = (merchant_fee * rule.partner_share_bps // 10000) + rule.partner_fixed_fee_minor
    if partner_commission > merchant_fee + customer_fee:
        raise HTTPException(status_code=422, detail="Partner commission exceeds total collected fees")
    gross_platform_revenue = merchant_fee + customer_fee - partner_commission
    net_margin = gross_platform_revenue - estimated_provider_cost_minor
    return {
        "currency": rule.currency,
        "amount_minor": amount_minor,
        "merchant_fee_minor": merchant_fee,
        "customer_fee_minor": customer_fee,
        "partner_commission_minor": partner_commission,
        "estimated_provider_cost_minor": estimated_provider_cost_minor,
        "gross_platform_revenue_minor": gross_platform_revenue,
        "estimated_net_margin_minor": net_margin,
        "negative_margin": net_margin < 0,
        "rule_id": str(rule.id),
        "rule_version": rule.version,
    }
