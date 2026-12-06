"""Billing software provider adapter interface."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from datetime import datetime
import hashlib
import hmac
from typing import Any

from app.schemas.billing import BillingWebhookPayload


def compute_hmac_signature(*, timestamp: str, raw_body: bytes, secret: str) -> str:
    """Compute canonical sha256 HMAC signature over '<timestamp>.<raw_body>'."""
    signed_payload = f"{timestamp}.".encode("utf-8") + raw_body
    digest = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class BillingProviderAdapter(ABC):
    """Abstract adapter interface decoupled from any proprietary POS/billing API."""

    @abstractmethod
    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        headers: Mapping[str, str],
        secret: str,
        max_skew_seconds: int,
    ) -> None:
        """Validate request signature and timestamp to prevent tampering and replay attacks."""

    @abstractmethod
    def parse_webhook_event(self, payload: dict[str, Any]) -> BillingWebhookPayload:
        """Normalize incoming provider payload into internal BillingWebhookPayload."""

    @abstractmethod
    async def poll_sales_since(
        self,
        *,
        api_base_url: str,
        decrypted_credentials: str | None,
        since: datetime,
    ) -> list[BillingWebhookPayload]:
        """Poll external billing API when webhooks are unavailable."""
