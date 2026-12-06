export type RoleName = "SUPER_ADMIN" | "BRANCH_MANAGER";

export interface AuthenticatedUser {
  id: string;
  email: string;
  full_name: string;
  role: RoleName;
  permissions: string[];
  branch_ids: string[];
  must_reset_password: boolean;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: AuthenticatedUser;
}

export interface UserSession {
  id: string;
  device_info: string | null;
  ip_address: string | null;
  expires_at: string;
  revoked_at: string | null;
  created_at: string;
}

export interface Branch {
  id: string;
  code: string;
  name: string;
  address: string | null;
  city: string | null;
  state: string | null;
  phone: string | null;
  email: string | null;
  gstin: string | null;
  timezone: string;
  currency_code: string;
  allow_negative_stock: boolean;
  is_active: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface Category {
  id: string;
  branch_id: string | null;
  parent_id: string | null;
  name: string;
  description: string | null;
  is_active: boolean;
  created_at: string;
}

export interface BranchProduct {
  id: string;
  branch_id: string;
  category_id: string | null;
  product_name: string;
  sku: string;
  barcode: string | null;
  brand: string | null;
  description: string | null;
  unit_of_measure: string;
  purchase_price: string;
  selling_price: string;
  tax_rate: string;
  is_tax_inclusive: boolean;
  hsn_code: string | null;
  minimum_stock_level: string;
  reorder_quantity: string;
  product_image: string | null;
  is_expiry_tracked: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface EffectivePrice {
  branch_product_id: string;
  sku: string;
  product_name: string;
  purchase_price: string;
  selling_price: string;
  tax_rate: string;
  is_tax_inclusive: boolean;
  is_promotional: boolean;
  base_price_ex_tax: string;
  tax_amount: string;
  final_price_inc_tax: string;
}

export interface PriceHistoryEntry {
  id: string;
  branch_id: string;
  branch_product_id: string;
  old_purchase_price: string | null;
  new_purchase_price: string;
  old_selling_price: string | null;
  new_selling_price: string;
  old_tax_rate: string | null;
  new_tax_rate: string;
  is_tax_inclusive: boolean;
  change_reason: string | null;
  changed_by: string | null;
  created_at: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface BranchInventoryItem {
  id: string;
  branch_id: string;
  branch_product_id: string;
  sku: string;
  product_name: string;
  unit_of_measure: string;
  available_quantity: string;
  reserved_quantity: string;
  damaged_quantity: string;
  expired_quantity: string;
  minimum_stock_level: string;
  purchase_price: string;
  selling_price: string;
  stock_cost_value: string;
  stock_retail_value: string;
  is_low_stock: boolean;
  is_out_of_stock: boolean;
  last_updated_at: string;
}

export interface InventoryValuationSummary {
  branch_id: string | null;
  total_skus: number;
  total_available_units: string;
  total_cost_value: string;
  total_retail_value: string;
  low_stock_count: number;
  out_of_stock_count: number;
}

export interface StockAgeingBucket {
  branch_product_id: string;
  sku: string;
  product_name: string;
  available_quantity: string;
  days_since_last_movement: number;
  ageing_bucket: "0-30_DAYS" | "31-60_DAYS" | "61-90_DAYS" | "90+_DAYS";
  cost_value: string;
}

export interface InventoryMovement {
  id: string;
  branch_id: string;
  branch_product_id: string;
  batch_id: string | null;
  movement_type: string;
  quantity_change: string;
  previous_quantity: string;
  resulting_quantity: string;
  unit_cost: string | null;
  reference_type: string;
  reference_id: string;
  user_id: string | null;
  reason: string | null;
  created_at: string;
}

export interface InventoryReconciliation {
  id: string;
  branch_id: string;
  reconciliation_number: string;
  status: string;
  notes: string | null;
  created_at: string;
  completed_at: string | null;
  items: {
    id: string;
    branch_product_id: string;
    system_quantity: string;
    counted_quantity: string;
    variance_quantity: string;
    reason: string | null;
  }[];
}

export interface Supplier {
  id: string;
  branch_id: string;
  supplier_code: string;
  name: string;
  contact_person: string | null;
  phone: string | null;
  email: string | null;
  gstin: string | null;
  address: string | null;
  payment_terms: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface PurchaseOrderItem {
  id: string;
  branch_product_id: string;
  ordered_quantity: string;
  received_quantity: string;
  unit_purchase_price: string;
  tax_rate: string;
  line_total: string;
}

export interface PurchaseOrder {
  id: string;
  branch_id: string;
  po_number: string;
  supplier_id: string;
  status: string;
  order_date: string;
  expected_delivery_date: string | null;
  subtotal: string;
  tax_amount: string;
  total_amount: string;
  payment_reference: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  items: PurchaseOrderItem[];
}

export interface ProductEquivalence {
  id: string;
  common_product_code: string | null;
  source_branch_product_id: string;
  target_branch_product_id: string;
  conversion_factor: string;
  is_bidirectional: boolean;
  is_active: boolean;
  created_at: string;
}

export interface StockTransferItem {
  id: string;
  source_branch_product_id: string;
  destination_branch_product_id: string;
  equivalence_id: string;
  requested_quantity: string;
  approved_quantity: string;
  dispatched_quantity: string;
  received_quantity: string;
  discrepancy_quantity: string;
  discrepancy_reason: string | null;
  unit_conversion_factor: string;
}

export interface StockTransfer {
  id: string;
  transfer_number: string;
  source_branch_id: string;
  destination_branch_id: string;
  status: string;
  requested_at: string | null;
  approved_at: string | null;
  dispatched_at: string | null;
  received_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
  items: StockTransferItem[];
}

export interface InventoryBatch {
  id: string;
  branch_id: string;
  branch_product_id: string;
  supplier_id: string | null;
  batch_number: string;
  manufacturing_date: string | null;
  expiry_date: string | null;
  received_quantity: string;
  remaining_quantity: string;
  unit_cost: string;
  status: string;
  days_to_expiry: number | null;
  created_at: string;
}

export interface BillingIntegration {
  id: string;
  branch_id: string;
  provider_name: string;
  api_base_url: string;
  authentication_type: string;
  polling_enabled: boolean;
  polling_interval_seconds: number;
  status: string;
  last_successful_sync: string | null;
  last_failed_sync: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExternalProductMapping {
  id: string;
  integration_id: string;
  external_product_id: string;
  branch_product_id: string;
  external_sku: string | null;
  external_barcode: string | null;
  is_active: boolean;
}

export interface BillingEvent {
  id: string;
  integration_id: string;
  external_event_id: string;
  idempotency_key: string;
  event_type: string;
  signature_verified: boolean;
  processing_status: string;
  retry_count: number;
  received_at: string;
  processed_at: string | null;
  error_message: string | null;
}

export interface SalesTransactionItem {
  id: string;
  branch_product_id: string;
  external_product_id: string;
  quantity: string;
  returned_quantity: string;
  unit_price: string;
  discount: string;
  tax: string;
  final_amount: string;
}

export interface SalesTransaction {
  id: string;
  branch_id: string;
  integration_id: string;
  external_transaction_id: string;
  original_sales_transaction_id: string | null;
  transaction_date: string;
  subtotal: string;
  discount: string;
  tax: string;
  total: string;
  status: string;
  processed_at: string;
  items: SalesTransactionItem[];
}

export interface BillingReconciliationReport {
  integration_id: string;
  branch_id: string;
  total_completed_sales_units: string;
  total_returned_units: string;
  net_billed_units: string;
  net_ledger_deducted_units: string;
  discrepancy_units: string;
  is_reconciled: boolean;
  failed_events_count: number;
}

export interface BranchSummary {
  branch_id: string;
  branch_code: string;
  branch_name: string;
  active_products: number;
  stock_cost_value: string;
  stock_retail_value: string;
  low_stock_count: number;
  out_of_stock_count: number;
  expiring_soon_count: number;
  pending_transfers_in: number;
  pending_transfers_out: number;
  open_purchase_orders: number;
  sales_revenue_30d: string;
  purchase_spend_30d: string;
  integration_status: string;
  last_successful_sync: string | null;
  sync_delayed: boolean;
}

export interface SuperAdminDashboard {
  branches: BranchSummary[];
  total_active_products: number;
  consolidated_cost_value: string;
  consolidated_retail_value: string;
  total_sales_30d: string;
  total_purchases_30d: string;
  total_low_stock_alerts: number;
  total_expiring_alerts: number;
  pending_transfers_count: number;
  unhealthy_integrations_count: number;
}

export interface BranchDashboard {
  summary: BranchSummary;
  daily_sales: { period: string; revenue: string; transactions: number }[];
  monthly_sales: { period: string; revenue: string; transactions: number }[];
  category_stock: { category_name: string; units: string; cost_value: string }[];
  fast_moving_products: {
    branch_product_id: string;
    sku: string;
    product_name: string;
    units_sold_30d: string;
    revenue_30d: string;
    available_quantity: string;
  }[];
  slow_moving_products: {
    branch_product_id: string;
    sku: string;
    product_name: string;
    units_sold_30d: string;
    revenue_30d: string;
    available_quantity: string;
  }[];
}

export interface BranchIntelligence {
  branch_id: string;
  is_advisory: boolean;
  requires_user_approval: boolean;
  methodology_note: string;
  abc_analysis: {
    branch_product_id: string;
    sku: string;
    product_name: string;
    revenue_30d: string;
    revenue_share_pct: string;
    abc_class: "A" | "B" | "C";
  }[];
  reorder_recommendations: {
    branch_product_id: string;
    sku: string;
    product_name: string;
    available_quantity: string;
    minimum_stock_level: string;
    avg_daily_sales: string;
    projected_7d_demand: string;
    recommended_order_qty: string;
    reason: string;
  }[];
  unusual_adjustments: {
    movement_id: string;
    branch_product_id: string;
    movement_type: string;
    quantity_change: string;
    reason: string | null;
    created_at: string;
  }[];
}

export interface AppNotification {
  id: string;
  branch_id: string | null;
  category: string;
  severity: string;
  title: string;
  message: string;
  reference_type: string | null;
  reference_id: string | null;
  is_read: boolean;
  created_at: string;
}

export interface UserAccount {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role_name: RoleName;
  branch_ids: string[];
  is_active: boolean;
  must_reset_password: boolean;
  created_at: string;
  updated_at: string;
}

export interface AuditLogEntry {
  id: string;
  branch_id: string | null;
  user_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  old_values: Record<string, unknown> | null;
  new_values: Record<string, unknown> | null;
  ip_address: string | null;
  request_id: string | null;
  created_at: string;
}
