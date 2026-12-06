# Billing Software Integration Guide

This platform does **not** assume a proprietary POS vendor contract. Instead, it exposes a configurable provider adapter interface (`app/integrations/base.py`) and a default signed-webhook + polling adapter (`app/integrations/configurable_adapter.py`).

## Exact Provider Details Needed to Complete a Branch Connection

For each of the 4 physical branches, supply:
1. **Provider Name & API Base URL** (for polling fallback or reconciliation calls).
2. **Authentication Method & Credentials**:
   - Webhook HMAC Shared Secret (`webhook_secret`, min 16 chars; encrypted at rest via `FIELD_ENCRYPTION_KEY` / AWS Secrets Manager).
   - Optional Outbound API Token/Key (`api_credentials`) for polling `/sales?since=<ISO8601>`.
3. **External Product Mapping**:
   - Map each POS `external_product_id` to the branch's `branch_product_id` via `POST /api/v1/integrations/{integration_id}/mappings`.
4. **Supported Webhook Event Types**:
   - `SALE`, `SALE_FAILED`, `SALE_CANCELLED`, `PARTIAL_RETURN`, `COMPLETE_RETURN`.

## Webhook Security & Idempotency Contract

- **Endpoint:** `POST /api/v1/integrations/{integration_id}/webhooks/sales`
- **Headers Required:**
  - `X-Webhook-Timestamp`: UTC Unix epoch seconds (must be within `±300s` by default to prevent replay attacks).
  - `X-Webhook-Signature`: `sha256=<hex>` computed as HMAC-SHA256 over `b"<timestamp>." + raw_request_body`.
- **Idempotency:**
  - Every incoming event is persisted in `billing_events` with `UNIQUE(integration_id, idempotency_key)` and `sales_transactions` with `UNIQUE(integration_id, external_transaction_id)`.
  - Duplicate deliveries return `200 OK` (`processing_status = "DUPLICATE_IGNORED"`) without deducting inventory twice.
  - Failed events are captured with `processing_status = "FAILED"`, generate a `BILLING_ERROR` notification, and can be replayed via `POST /api/v1/integrations/{integration_id}/events/{event_id}/retry`.
