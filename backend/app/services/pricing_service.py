"""Branch-specific decimal pricing, scheduled/promotional rules, and price history service."""

from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
import uuid

from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import BusinessRuleError, NotFoundError
from app.database.base import utc_now
from app.models.catalog import BranchPrice, BranchProduct, PriceHistory
from app.repositories.audit_repo import AuditRepository
from app.schemas.catalog import BranchPriceUpdateRequest, EffectivePriceOut

TWO_DP = Decimal("0.01")
HUNDRED = Decimal("100")


def compute_tax_breakdown(
    *, selling_price: Decimal, tax_rate: Decimal, is_tax_inclusive: bool
) -> tuple[Decimal, Decimal, Decimal]:
    """Compute (base_price_ex_tax, tax_amount, final_price_inc_tax) using exact Decimal math."""
    if is_tax_inclusive:
        divisor = Decimal("1") + (tax_rate / HUNDRED)
        base = (selling_price / divisor).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        final_inc = selling_price.quantize(TWO_DP, rounding=ROUND_HALF_UP)
        tax_amt = (final_inc - base).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        return base, tax_amt, final_inc

    base = selling_price.quantize(TWO_DP, rounding=ROUND_HALF_UP)
    tax_amt = (base * tax_rate / HUNDRED).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    final_inc = (base + tax_amt).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    return base, tax_amt, final_inc


class PricingService:
    """Manages strictly branch-scoped pricing and immutable price history."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.audit = AuditRepository(db)

    def _get_product(self, branch_id: uuid.UUID, product_id: uuid.UUID) -> BranchProduct:
        product = self.db.scalar(
            select(BranchProduct).where(
                BranchProduct.id == product_id,
                BranchProduct.branch_id == branch_id,
                BranchProduct.deleted_at.is_(None),
            )
        )
        if product is None:
            raise NotFoundError("Product not found in this branch.")
        return product

    def get_effective_price(
        self, branch_id: uuid.UUID, product_id: uuid.UUID, *, at_time: datetime | None = None
    ) -> EffectivePriceOut:
        product = self._get_product(branch_id, product_id)
        target_ts = at_time or utc_now()
        if target_ts.tzinfo is None:
            target_ts = target_ts.replace(tzinfo=UTC)

        active_rules = list(
            self.db.scalars(
                select(BranchPrice)
                .where(
                    BranchPrice.branch_id == branch_id,
                    BranchPrice.branch_product_id == product.id,
                    BranchPrice.effective_from <= target_ts,
                    or_(BranchPrice.effective_until.is_(None), BranchPrice.effective_until >= target_ts),
                )
                .order_by(
                    desc(BranchPrice.is_promotional),
                    desc(BranchPrice.effective_from),
                    desc(BranchPrice.created_at),
                )
            ).all()
        )

        if active_rules:
            rule = active_rules[0]
            purchase_price = rule.purchase_price
            selling_price = rule.selling_price
            tax_rate = rule.tax_rate
            is_tax_inclusive = rule.is_tax_inclusive
            is_promotional = rule.is_promotional
        else:
            purchase_price = product.purchase_price
            selling_price = product.selling_price
            tax_rate = product.tax_rate
            is_tax_inclusive = product.is_tax_inclusive
            is_promotional = False

        base, tax_amt, final_inc = compute_tax_breakdown(
            selling_price=selling_price, tax_rate=tax_rate, is_tax_inclusive=is_tax_inclusive
        )
        return EffectivePriceOut(
            branch_product_id=product.id,
            sku=product.sku,
            product_name=product.product_name,
            purchase_price=purchase_price,
            selling_price=selling_price,
            tax_rate=tax_rate,
            is_tax_inclusive=is_tax_inclusive,
            is_promotional=is_promotional,
            base_price_ex_tax=base,
            tax_amount=tax_amt,
            final_price_inc_tax=final_inc,
        )

    def list_branch_prices(self, branch_id: uuid.UUID) -> list[EffectivePriceOut]:
        products = list(
            self.db.scalars(
                select(BranchProduct)
                .where(BranchProduct.branch_id == branch_id, BranchProduct.deleted_at.is_(None))
                .order_by(BranchProduct.product_name.asc())
            ).all()
        )
        return [self.get_effective_price(branch_id, p.id) for p in products]

    def update_price(
        self,
        branch_id: uuid.UUID,
        product_id: uuid.UUID,
        data: BranchPriceUpdateRequest,
        *,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
        request_id: str | None = None,
    ) -> BranchPrice:
        product = self._get_product(branch_id, product_id)
        now = utc_now()
        effective_from = data.effective_from or now
        if effective_from.tzinfo is None:
            effective_from = effective_from.replace(tzinfo=UTC)

        effective_until = data.effective_until
        if effective_until is not None:
            if effective_until.tzinfo is None:
                effective_until = effective_until.replace(tzinfo=UTC)
            if effective_until <= effective_from:
                raise BusinessRuleError("effective_until must be strictly after effective_from.")

        price_rule = BranchPrice(
            branch_id=branch_id,
            branch_product_id=product.id,
            purchase_price=data.purchase_price,
            selling_price=data.selling_price,
            tax_rate=data.tax_rate,
            is_tax_inclusive=data.is_tax_inclusive,
            is_promotional=data.is_promotional,
            effective_from=effective_from,
            effective_until=effective_until,
            updated_by=actor_id,
        )
        self.db.add(price_rule)

        # Record immutable price history
        self.db.add(
            PriceHistory(
                branch_id=branch_id,
                branch_product_id=product.id,
                old_purchase_price=product.purchase_price,
                new_purchase_price=data.purchase_price,
                old_selling_price=product.selling_price,
                new_selling_price=data.selling_price,
                old_tax_rate=product.tax_rate,
                new_tax_rate=data.tax_rate,
                is_tax_inclusive=data.is_tax_inclusive,
                change_reason=data.change_reason or ("PROMOTIONAL_PRICE" if data.is_promotional else "PRICE_UPDATE"),
                changed_by=actor_id,
            )
        )

        # If this is an immediate non-promotional base price update, sync BranchProduct snapshot
        if effective_from <= now and not data.is_promotional:
            product.purchase_price = data.purchase_price
            product.selling_price = data.selling_price
            product.tax_rate = data.tax_rate
            product.is_tax_inclusive = data.is_tax_inclusive

        self.audit.create(
            branch_id=branch_id,
            user_id=actor_id,
            action="PRICE_UPDATED",
            entity_type="branch_price",
            entity_id=str(product.id),
            old_values={
                "purchase_price": str(product.purchase_price),
                "selling_price": str(product.selling_price),
            },
            new_values={
                "purchase_price": str(data.purchase_price),
                "selling_price": str(data.selling_price),
                "is_promotional": data.is_promotional,
                "effective_from": effective_from.isoformat(),
            },
            ip_address=ip_address,
            request_id=request_id,
        )
        self.db.commit()
        self.db.refresh(price_rule)
        return price_rule

    def list_price_history(self, branch_id: uuid.UUID, product_id: uuid.UUID) -> list[PriceHistory]:
        self._get_product(branch_id, product_id)
        return list(
            self.db.scalars(
                select(PriceHistory)
                .where(PriceHistory.branch_id == branch_id, PriceHistory.branch_product_id == product_id)
                .order_by(desc(PriceHistory.created_at))
            ).all()
        )
