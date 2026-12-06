"""Billing integration, transactional inbox processing, and sales reconciliation service."""

from collections.abc import Mapping
from decimal import Decimal
import json
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.core.security import decrypt_secret, encrypt_secret
from app.database.base import utc_now
from app.integrations.configurable_adapter import get_billing_adapter
from app.models.billing import (
    BillingEvent,
    BillingIntegration,
    ExternalProductMapping,
    OutboxEvent,
    SalesTransaction,
    SalesTransactionItem,
)
from app.models.catalog import BranchProduct
from app.models.inventory import InventoryMovement
from app.models.notification import Notification
from app.repositories.audit_repo import AuditRepository
from app.schemas.billing import (
    BillingIntegrationCreate,
    BillingReconciliationReportOut,
    BillingWebhookAck,
    BillingWebhookPayload,
    ExternalProductMappingCreate,
)
from app.services.inventory_service import InventoryService


class BillingService:
    """Handles per-branch billing integrations, idempotent webhooks, returns, and reconciliation."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditRepository(db)
        self.inventory = InventoryService(db)
        self.settings = get_settings()

    # ---- Integration Configuration ----
    def list_integrations(self, branch_id: uuid.UUID) -> list[BillingIntegration]:
        return list(
            self.db.scalars(
                select(BillingIntegration).where(BillingIntegration.branch_id == branch_id)
            ).all()
        )

    def get_integration(self, integration_id: uuid.UUID) -> BillingIntegration:
        integ = self.db.get(BillingIntegration, integration_id)
        if integ is None:
            raise NotFoundError("Billing integration not found.")
        return integ

    def create_integration(
        self, branch_id: uuid.UUID, data: BillingIntegrationCreate, *, actor_id: uuid.UUID
    ) -> BillingIntegration:
        enc_creds = encrypt_secret(data.api_credentials) if data.api_credentials else None
        enc_secret = encrypt_secret(data.webhook_secret)
        integ = BillingIntegration(
            branch_id=branch_id,
            provider_name=data.provider_name.strip(),
            api_base_url=data.api_base_url.strip(),
            authentication_type=data.authentication_type,
            encrypted_credentials_reference=enc_creds,
            webhook_secret_reference=enc_secret,
            polling_enabled=data.polling_enabled,
            polling_interval_seconds=data.polling_interval_seconds,
            retry_policy=data.retry_policy or {"max_retries": 5, "backoff_seconds": 30},
            status="ACTIVE",
        )
        self.db.add(integ)
        self.db.flush()
        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="BILLING_INTEGRATION_CREATED",
            entity_type="billing_integration",
            entity_id=str(integ.id),
            new_values={"provider_name": integ.provider_name, "api_base_url": integ.api_base_url},
        )
        self.db.commit()
        self.db.refresh(integ)
        return integ

    def create_product_mapping(
        self, integration_id: uuid.UUID, data: ExternalProductMappingCreate, *, actor_id: uuid.UUID
    ) -> ExternalProductMapping:
        integ = self.get_integration(integration_id)
        prod = self.db.scalar(
            select(BranchProduct).where(
                BranchProduct.id == data.branch_product_id,
                BranchProduct.branch_id == integ.branch_id,
                BranchProduct.deleted_at.is_(None),
            )
        )
        if prod is None:
            raise NotFoundError("Target branch product does not belong to this integration's branch.")

        dup = self.db.scalar(
            select(ExternalProductMapping).where(
                ExternalProductMapping.integration_id == integ.id,
                ExternalProductMapping.external_product_id == data.external_product_id,
            )
        )
        if dup:
            raise ConflictError(f"External product '{data.external_product_id}' is already mapped on this integration.")

        mapping = ExternalProductMapping(
            integration_id=integ.id,
            external_product_id=data.external_product_id.strip(),
            branch_product_id=prod.id,
            external_sku=data.external_sku,
            external_barcode=data.external_barcode,
        )
        self.db.add(mapping)
        self.db.flush()
        self.audit.create(
            branch_id=integ.branch_id,
            user_id=actor_id,
            action="EXTERNAL_PRODUCT_MAPPED",
            entity_type="external_product_mapping",
            entity_id=str(mapping.id),
            new_values={
                "external_product_id": mapping.external_product_id,
                "branch_product_id": str(mapping.branch_product_id),
            },
        )
        self.db.commit()
        self.db.refresh(mapping)
        return mapping

    def list_mappings(self, integration_id: uuid.UUID) -> list[ExternalProductMapping]:
        return list(
            self.db.scalars(
                select(ExternalProductMapping).where(ExternalProductMapping.integration_id == integration_id)
            ).all()
        )

    # ---- Transactional Inbox & Event Execution ----
    def receive_webhook(
        self,
        *,
        integration_id: uuid.UUID,
        raw_body: bytes,
        headers: Mapping[str, str],
    ) -> BillingWebhookAck:
        integ = self.get_integration(integration_id)
        if integ.status == "PAUSED":
            raise BusinessRuleError("Billing integration is currently paused.")

        adapter = get_billing_adapter(integ.provider_name)
        webhook_secret = decrypt_secret(integ.webhook_secret_reference)
        adapter.verify_webhook_signature(
            raw_body=raw_body,
            headers=headers,
            secret=webhook_secret,
            max_skew_seconds=self.settings.BILLING_WEBHOOK_MAX_SKEW_SECONDS,
        )

        raw_json = json.loads(raw_body.decode("utf-8"))
        payload = adapter.parse_webhook_event(raw_json)
        return self._ingest_and_process(integ=integ, payload=payload, signature_verified=True)

    def _ingest_and_process(
        self,
        *,
        integ: BillingIntegration,
        payload: BillingWebhookPayload,
        signature_verified: bool,
    ) -> BillingWebhookAck:
        # 1. Transactional inbox duplicate check
        existing_event = self.db.scalar(
            select(BillingEvent).where(
                BillingEvent.integration_id == integ.id,
                BillingEvent.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_event is not None:
            if existing_event.processing_status == "PROCESSED":
                return BillingWebhookAck(
                    event_id=existing_event.id,
                    processing_status="DUPLICATE_IGNORED",
                    message="Duplicate billing event safely ignored (already processed).",
                )
            event = existing_event
        else:
            event = BillingEvent(
                integration_id=integ.id,
                external_event_id=payload.external_event_id,
                idempotency_key=payload.idempotency_key,
                event_type=payload.event_type,
                payload_reference=payload.model_dump(mode="json"),
                signature_verified=signature_verified,
                processing_status="PENDING",
            )
            self.db.add(event)
            try:
                self.db.flush()
            except IntegrityError:
                self.db.rollback()
                return BillingWebhookAck(
                    event_id=uuid.uuid4(),
                    processing_status="DUPLICATE_IGNORED",
                    message="Concurrent duplicate billing event safely ignored.",
                )

        # 2. Execute domain business logic atomically using a savepoint so failures persist FAILED inbox row
        try:
            with self.db.begin_nested():
                tx = self._execute_billing_event(integ=integ, payload=payload)
            now = utc_now()
            event.processing_status = "PROCESSED"
            event.processed_at = now
            event.error_message = None
            integ.last_successful_sync = now
            integ.last_error = None
            integ.status = "ACTIVE"
            self.db.commit()
            return BillingWebhookAck(
                event_id=event.id,
                processing_status="PROCESSED",
                sales_transaction_id=tx.id if tx else None,
                message=f"Billing event '{payload.event_type}' processed.",
            )
        except Exception as exc:
            now = utc_now()
            event.processing_status = "FAILED"
            event.retry_count += 1
            event.error_message = str(exc)
            integ.last_failed_sync = now
            integ.last_error = str(exc)
            integ.status = "ERROR"
            self.db.add(
                Notification(
                    branch_id=integ.branch_id,
                    category="BILLING_ERROR",
                    severity="CRITICAL",
                    title=f"Billing integration error ({integ.provider_name})",
                    message=f"Event {payload.external_event_id} failed: {exc}",
                    reference_type="billing_event",
                    reference_id=str(event.id),
                )
            )
            self.db.commit()
            raise

    def _resolve_mapping(self, integration_id: uuid.UUID, external_product_id: str) -> ExternalProductMapping:
        mapping = self.db.scalar(
            select(ExternalProductMapping).where(
                ExternalProductMapping.integration_id == integration_id,
                ExternalProductMapping.external_product_id == external_product_id,
                ExternalProductMapping.is_active.is_(True),
            )
        )
        if mapping is None:
            raise BusinessRuleError(
                f"Unmapped external product ID '{external_product_id}' for integration '{integration_id}'."
            )
        return mapping

    def _execute_billing_event(
        self, *, integ: BillingIntegration, payload: BillingWebhookPayload
    ) -> SalesTransaction | None:
        # Never reduce stock for failed bills
        if payload.event_type == "SALE_FAILED" or payload.bill_status == "FAILED":
            existing = self.db.scalar(
                select(SalesTransaction).where(
                    SalesTransaction.integration_id == integ.id,
                    SalesTransaction.external_transaction_id == payload.external_transaction_id,
                )
            )
            if existing is None:
                failed_tx = SalesTransaction(
                    branch_id=integ.branch_id,
                    integration_id=integ.id,
                    external_transaction_id=payload.external_transaction_id,
                    transaction_date=payload.transaction_date,
                    subtotal=payload.subtotal,
                    discount=payload.discount,
                    tax=payload.tax,
                    total=payload.total,
                    status="FAILED",
                )
                self.db.add(failed_tx)
                self.db.flush()
                return failed_tx
            return existing

        if payload.event_type == "SALE":
            if payload.bill_status == "CANCELLED":
                raise BusinessRuleError("SALE event cannot carry CANCELLED bill_status without SALE_CANCELLED.")
            existing = self.db.scalar(
                select(SalesTransaction).where(
                    SalesTransaction.integration_id == integ.id,
                    SalesTransaction.external_transaction_id == payload.external_transaction_id,
                )
            )
            if existing is not None:
                return existing

            if not payload.items:
                raise BusinessRuleError("SALE event must include at least one line item.")

            tx = SalesTransaction(
                branch_id=integ.branch_id,
                integration_id=integ.id,
                external_transaction_id=payload.external_transaction_id,
                transaction_date=payload.transaction_date,
                subtotal=payload.subtotal,
                discount=payload.discount,
                tax=payload.tax,
                total=payload.total,
                status="COMPLETED",
            )
            self.db.add(tx)
            self.db.flush()

            for item in payload.items:
                mapping = self._resolve_mapping(integ.id, item.external_product_id)
                self.db.add(
                    SalesTransactionItem(
                        sales_transaction_id=tx.id,
                        branch_product_id=mapping.branch_product_id,
                        external_product_id=item.external_product_id,
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                        discount=item.discount,
                        tax=item.tax,
                        final_amount=item.final_amount,
                    )
                )
                self.inventory.apply_movement(
                    branch_id=integ.branch_id,
                    branch_product_id=mapping.branch_product_id,
                    movement_type="SALE",
                    quantity_change=item.quantity,
                    reference_type="SALES_TRANSACTION",
                    reference_id=payload.external_transaction_id,
                    user_id=None,
                    reason=f"Billing sale {payload.external_transaction_id}",
                    commit=False,
                )

            self.db.add(
                OutboxEvent(
                    branch_id=integ.branch_id,
                    aggregate_type="sales_transaction",
                    aggregate_id=str(tx.id),
                    event_type="SALE_RECORDED",
                    payload={"external_transaction_id": tx.external_transaction_id, "total": str(tx.total)},
                )
            )
            self.db.flush()
            return tx

        if payload.event_type == "SALE_CANCELLED":
            target_ext_id = payload.original_external_transaction_id or payload.external_transaction_id
            orig = self.db.scalar(
                select(SalesTransaction).where(
                    SalesTransaction.integration_id == integ.id,
                    SalesTransaction.external_transaction_id == target_ext_id,
                )
            )
            if orig is None:
                # Cancellation of a bill that was never completed -> record cancelled without deducting stock
                cancelled_tx = SalesTransaction(
                    branch_id=integ.branch_id,
                    integration_id=integ.id,
                    external_transaction_id=payload.external_transaction_id,
                    transaction_date=payload.transaction_date,
                    subtotal=payload.subtotal,
                    discount=payload.discount,
                    tax=payload.tax,
                    total=payload.total,
                    status="CANCELLED",
                )
                self.db.add(cancelled_tx)
                self.db.flush()
                return cancelled_tx

            if orig.status == "CANCELLED":
                return orig

            for line in orig.items:
                unreturned = line.quantity - line.returned_quantity
                if unreturned > Decimal("0"):
                    line.returned_quantity = line.quantity
                    self.inventory.apply_movement(
                        branch_id=integ.branch_id,
                        branch_product_id=line.branch_product_id,
                        movement_type="SALES_RETURN",
                        quantity_change=unreturned,
                        reference_type="SALES_CANCELLATION",
                        reference_id=payload.external_transaction_id,
                        user_id=None,
                        reason=f"Bill {orig.external_transaction_id} cancelled",
                        commit=False,
                    )
            orig.status = "CANCELLED"
            self.db.flush()
            return orig

        if payload.event_type in ("PARTIAL_RETURN", "COMPLETE_RETURN"):
            orig_id = payload.original_external_transaction_id
            if not orig_id:
                raise BusinessRuleError("Return event requires original_external_transaction_id.")

            orig = self.db.scalar(
                select(SalesTransaction).where(
                    SalesTransaction.integration_id == integ.id,
                    SalesTransaction.external_transaction_id == orig_id,
                )
            )
            if orig is None or orig.status in ("FAILED", "CANCELLED"):
                raise BusinessRuleError(f"Original completed sales transaction '{orig_id}' not found for return.")

            orig_items_by_ext = {item.external_product_id: item for item in orig.items}
            return_tx = SalesTransaction(
                branch_id=integ.branch_id,
                integration_id=integ.id,
                external_transaction_id=payload.external_transaction_id,
                original_sales_transaction_id=orig.id,
                transaction_date=payload.transaction_date,
                subtotal=payload.subtotal,
                discount=payload.discount,
                tax=payload.tax,
                total=payload.total,
                status="RETURNED",
            )
            self.db.add(return_tx)
            self.db.flush()

            items_to_return = payload.items
            if payload.event_type == "COMPLETE_RETURN" and not items_to_return:
                # Reverse all remaining unreturned lines
                for orig_line in orig.items:
                    rem = orig_line.quantity - orig_line.returned_quantity
                    if rem > Decimal("0"):
                        orig_line.returned_quantity = orig_line.quantity
                        self.db.add(
                            SalesTransactionItem(
                                sales_transaction_id=return_tx.id,
                                branch_product_id=orig_line.branch_product_id,
                                external_product_id=orig_line.external_product_id,
                                quantity=rem,
                                unit_price=orig_line.unit_price,
                                discount=Decimal("0.00"),
                                tax=Decimal("0.00"),
                                final_amount=(rem * orig_line.unit_price),
                            )
                        )
                        self.inventory.apply_movement(
                            branch_id=integ.branch_id,
                            branch_product_id=orig_line.branch_product_id,
                            movement_type="SALES_RETURN",
                            quantity_change=rem,
                            reference_type="SALES_RETURN",
                            reference_id=payload.external_transaction_id,
                            user_id=None,
                            reason=f"Complete return for bill {orig.external_transaction_id}",
                            commit=False,
                        )
            else:
                if not items_to_return:
                    raise BusinessRuleError("PARTIAL_RETURN requires items.")
                for ret_item in items_to_return:
                    orig_line = orig_items_by_ext.get(ret_item.external_product_id)
                    if orig_line is None:
                        raise BusinessRuleError(
                            f"Product '{ret_item.external_product_id}' was not part of original bill '{orig_id}'."
                        )
                    available_to_return = orig_line.quantity - orig_line.returned_quantity
                    if ret_item.quantity > available_to_return:
                        raise BusinessRuleError(
                            f"Return quantity ({ret_item.quantity}) exceeds unreturned quantity ({available_to_return})."
                        )
                    orig_line.returned_quantity += ret_item.quantity
                    self.db.add(
                        SalesTransactionItem(
                            sales_transaction_id=return_tx.id,
                            branch_product_id=orig_line.branch_product_id,
                            external_product_id=ret_item.external_product_id,
                            quantity=ret_item.quantity,
                            unit_price=ret_item.unit_price,
                            discount=ret_item.discount,
                            tax=ret_item.tax,
                            final_amount=ret_item.final_amount,
                        )
                    )
                    self.inventory.apply_movement(
                        branch_id=integ.branch_id,
                        branch_product_id=orig_line.branch_product_id,
                        movement_type="SALES_RETURN",
                        quantity_change=ret_item.quantity,
                        reference_type="SALES_RETURN",
                        reference_id=payload.external_transaction_id,
                        user_id=None,
                        reason=f"Return for bill {orig.external_transaction_id}",
                        commit=False,
                    )

            all_returned = all(line.returned_quantity >= line.quantity for line in orig.items)
            orig.status = "RETURNED" if all_returned else "PARTIALLY_RETURNED"
            self.db.flush()
            return return_tx

        raise BusinessRuleError(f"Unsupported billing event type: '{payload.event_type}'.")

    def retry_failed_event(self, integration_id: uuid.UUID, event_id: uuid.UUID) -> BillingWebhookAck:
        integ = self.get_integration(integration_id)
        event = self.db.scalar(
            select(BillingEvent).where(BillingEvent.id == event_id, BillingEvent.integration_id == integration_id)
        )
        if event is None:
            raise NotFoundError("Billing event not found.")
        if event.processing_status == "PROCESSED":
            return BillingWebhookAck(
                event_id=event.id,
                processing_status="ALREADY_PROCESSED",
                message="Event already processed.",
            )
        payload = BillingWebhookPayload.model_validate(event.payload_reference)
        return self._ingest_and_process(integ=integ, payload=payload, signature_verified=event.signature_verified)

    def list_events(self, integration_id: uuid.UUID) -> list[BillingEvent]:
        return list(
            self.db.scalars(
                select(BillingEvent)
                .where(BillingEvent.integration_id == integration_id)
                .order_by(desc(BillingEvent.received_at))
            ).all()
        )

    def list_sales(self, branch_id: uuid.UUID) -> list[SalesTransaction]:
        return list(
            self.db.scalars(
                select(SalesTransaction)
                .where(SalesTransaction.branch_id == branch_id)
                .order_by(desc(SalesTransaction.transaction_date))
            ).all()
        )

    def reconcile_sales_vs_inventory(self, integration_id: uuid.UUID) -> BillingReconciliationReportOut:
        integ = self.get_integration(integration_id)

        billed_sold = self.db.scalar(
            select(func.coalesce(func.sum(SalesTransactionItem.quantity), 0))
            .join(SalesTransaction, SalesTransaction.id == SalesTransactionItem.sales_transaction_id)
            .where(
                SalesTransaction.integration_id == integ.id,
                SalesTransaction.original_sales_transaction_id.is_(None),
                SalesTransaction.status.in_(("COMPLETED", "PARTIALLY_RETURNED", "RETURNED", "CANCELLED")),
            )
        ) or Decimal("0")

        billed_returned = self.db.scalar(
            select(func.coalesce(func.sum(SalesTransactionItem.returned_quantity), 0))
            .join(SalesTransaction, SalesTransaction.id == SalesTransactionItem.sales_transaction_id)
            .where(
                SalesTransaction.integration_id == integ.id,
                SalesTransaction.original_sales_transaction_id.is_(None),
            )
        ) or Decimal("0")

        net_billed = Decimal(billed_sold) - Decimal(billed_returned)

        ledger_sale = self.db.scalar(
            select(func.coalesce(func.sum(InventoryMovement.quantity_change), 0)).where(
                InventoryMovement.branch_id == integ.branch_id,
                InventoryMovement.movement_type == "SALE",
            )
        ) or Decimal("0")
        ledger_return = self.db.scalar(
            select(func.coalesce(func.sum(InventoryMovement.quantity_change), 0)).where(
                InventoryMovement.branch_id == integ.branch_id,
                InventoryMovement.movement_type == "SALES_RETURN",
            )
        ) or Decimal("0")

        # ledger_sale is negative, ledger_return is positive -> net deducted = abs(ledger_sale) - ledger_return
        net_ledger_deducted = (-Decimal(ledger_sale)) - Decimal(ledger_return)
        discrepancy = net_billed - net_ledger_deducted
        failed_count = self.db.scalar(
            select(func.count(BillingEvent.id)).where(
                BillingEvent.integration_id == integ.id,
                BillingEvent.processing_status == "FAILED",
            )
        ) or 0

        return BillingReconciliationReportOut(
            integration_id=integ.id,
            branch_id=integ.branch_id,
            total_completed_sales_units=Decimal(billed_sold),
            total_returned_units=Decimal(billed_returned),
            net_billed_units=net_billed,
            net_ledger_deducted_units=net_ledger_deducted,
            discrepancy_units=discrepancy,
            is_reconciled=(discrepancy == Decimal("0") and failed_count == 0),
            failed_events_count=int(failed_count),
        )
