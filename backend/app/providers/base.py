from dataclasses import dataclass
from typing import Protocol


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

    def create_payment(self, request: PaymentRequest) -> PaymentResult:
        ...
