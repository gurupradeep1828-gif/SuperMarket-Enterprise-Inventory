"""Configurable generic webhook & polling adapter for external billing software."""

from collections.abc import Mapping
from datetime import UTC, datetime
import hmac
from typing import Any

import httpx

from app.core.exceptions import UnauthorizedError
from app.integrations.base import BillingProviderAdapter, compute_hmac_signature
from app.schemas.billing import BillingWebhookPayload


class ConfigurableBillingAdapter(BillingProviderAdapter):
    """Configurable provider adapter supporting HMAC-SHA256 webhooks and REST polling."""

    def verify_webhook_signature(
        self,
        *,
        raw_body: bytes,
        headers: Mapping[str, str],
        secret: str,
        max_skew_seconds: int,
    ) -> None:
        normalized_headers = {k.lower(): v for k, v in headers.items()}
        ts_str = normalized_headers.get("x-webhook-timestamp")
        sig = normalized_headers.get("x-webhook-signature")
        if not ts_str or not sig:
            raise UnauthorizedError("Missing X-Webhook-Timestamp or X-Webhook-Signature header.")

        try:
            ts_int = int(ts_str)
        except ValueError as exc:
            raise UnauthorizedError("Invalid X-Webhook-Timestamp header.") from exc

        now_ts = int(datetime.now(UTC).timestamp())
        if abs(now_ts - ts_int) > max_skew_seconds:
            raise UnauthorizedError("Webhook timestamp outside permitted replay window.")

        expected = compute_hmac_signature(timestamp=ts_str, raw_body=raw_body, secret=secret)
        if not hmac.compare_digest(expected, sig.strip()):
            raise UnauthorizedError("Invalid webhook signature.")

    def parse_webhook_event(self, payload: dict[str, Any]) -> BillingWebhookPayload:
        return BillingWebhookPayload.model_validate(payload)

    async def poll_sales_since(
        self,
        *,
        api_base_url: str,
        decrypted_credentials: str | None,
        since: datetime,
    ) -> list[BillingWebhookPayload]:
        headers: dict[str, str] = {}
        if decrypted_credentials:
            headers["Authorization"] = f"Bearer {decrypted_credentials}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{api_base_url.rstrip('/')}/sales",
                params={"since": since.isoformat()},
                headers=headers,
            )
            resp.raise_for_status()
            raw_items = resp.json()
            if isinstance(raw_items, dict):
                raw_items = raw_items.get("events", [])
            return [BillingWebhookPayload.model_validate(item) for item in raw_items]


def get_billing_adapter(_provider_name: str) -> BillingProviderAdapter:
    """Resolve adapter instance by provider name (extensible registry)."""
    return ConfigurableBillingAdapter()
