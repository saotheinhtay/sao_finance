from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProviderCapabilities:
    payment_acceptance: bool | None
    transfers: bool | None
    cash_in: bool | None
    cash_out: bool | None
    refunds: bool | None
    settlement_reports: bool | None
    live_enabled: bool
    integration_status: str


@dataclass(frozen=True)
class PaymentRequest:
    intent_id: str
    amount_minor: int
    currency: str
    description: str


@dataclass(frozen=True)
class PaymentResult:
    provider_reference: str
    status: str
    checkout_url: str | None = None
    qr_payload: str | None = None


class PaymentProviderAdapter(Protocol):
    provider_code: str
    capabilities: ProviderCapabilities

    def create_payment(self, request: PaymentRequest) -> PaymentResult:
        ...
