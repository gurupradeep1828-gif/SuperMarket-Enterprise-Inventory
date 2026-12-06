# Enterprise Multi-Branch Supermarket Inventory Management System

Production-oriented inventory, procurement, billing integration, stock transfer, and analytics platform for a supermarket operating **four independent branches** with centralized **Super Admin** oversight.

## Key Capabilities

- **Strict 4-Branch Isolation:** Branch managers access only their assigned branch(es); Super Admin monitors all 4 branches and consolidated metrics.
- **Independent Branch Catalogs & Pricing:** Branch-specific SKUs, barcodes, active flags, tax-inclusive/exclusive decimal pricing, scheduled/promotional pricing, immutable `price_history`, and cross-branch `product_equivalences` with unit conversion factors.
- **Immutable Inventory Ledger:** Transactional `branch_inventory` + `inventory_movements` ledger with row-level locking (`SELECT ... FOR UPDATE`), negative-stock prevention, damage/expiry isolation, valuation, ageing, and physical reconciliations.
- **Suppliers & Purchasing:** Branch-specific suppliers, PO approval workflow, partial/full goods receipts with rejections and batch/expiry capture, and purchase returns.
- **Configurable Billing Software API Integration:** Provider adapter interface, HMAC-SHA256 + timestamp replay-protected webhooks, transactional inbox (`billing_events`) guaranteeing idempotent stock deductions, partial/complete returns, cancelled bill reversals, retry queue, and billing-vs-ledger reconciliation.
- **Inter-Branch Transfers & FEFO Expiry:** Multi-step transfer workflow (`REQUESTED -> APPROVED -> IN_TRANSIT -> PARTIALLY_RECEIVED / COMPLETED`) reserving source stock on approval and adding destination stock only upon confirmed receipt.
- **Responsive Mobile-First PWA:** Desktop, tablet, and mobile interface with offline read-only guard preventing offline stock mutations.

## Quick Start (Local Development)

### Backend
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

### Frontend
```powershell
cd frontend
npm run dev
```

### Docker Compose (Full Stack with PostgreSQL 16)
```bash
docker compose up --build
```

## Documentation
- [Billing Integration Guide](docs/BILLING_INTEGRATION_GUIDE.md)
- [AWS Deployment & Cost Estimate](docs/AWS_DEPLOYMENT_AND_COST.md)
- Backup & Restore Scripts: `scripts/backup_postgres.sh` & `scripts/restore_postgres.sh`
