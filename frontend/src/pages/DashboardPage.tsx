import { Link, useOutletContext } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowRight,
  BrainCircuit,
  CalendarClock,
  ClipboardList,
  DollarSign,
  PackageX,
  RefreshCw,
  ShoppingCart,
  TrendingUp,
  Warehouse,
} from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import type {
  BranchDashboard,
  BranchIntelligence,
  BranchInventoryItem,
  InventoryBatch,
  InventoryMovement,
  PaginatedResponse,
  PurchaseOrder,
  SuperAdminDashboard,
} from "@/types/api";
import { KpiCard } from "@/components/ui/KpiCard";
import { Badge, Card, CardContent, CardHeader, CardTitle, EmptyState, ErrorState, Skeleton } from "@/components/ui/primitives";
import { formatCurrency, formatDate, formatDateTime, formatNumber } from "@/utils/cn";

interface OutletCtx {
  branchId: string;
}

export function DashboardPage() {
  const { branchId } = useOutletContext<OutletCtx>();
  const user = useAuthStore((s) => s.user);
  const isSuperAdmin = user?.role === "SUPER_ADMIN";

  const {
    data: superDash,
    isLoading: superLoading,
    isError: superError,
    error: superErrObj,
    refetch: refetchSuper,
  } = useQuery({
    queryKey: ["super-admin-dashboard"],
    queryFn: async () => (await apiClient.get<SuperAdminDashboard>("/reports/super-admin-dashboard")).data,
    enabled: isSuperAdmin,
  });

  const {
    data: branchDash,
    isLoading: branchLoading,
    isError: branchError,
    error: branchErrObj,
    refetch: refetchBranch,
  } = useQuery({
    queryKey: ["branch-dashboard", branchId],
    queryFn: async () => (await apiClient.get<BranchDashboard>(`/reports/branches/${branchId}/dashboard`)).data,
    enabled: !!branchId,
  });

  const { data: recentMovements } = useQuery({
    queryKey: ["dashboard-movements", branchId],
    queryFn: async () =>
      (await apiClient.get<PaginatedResponse<InventoryMovement>>(`/branches/${branchId}/inventory/movements?page_size=6`)).data,
    enabled: !!branchId,
  });

  const { data: lowStockItems = [] } = useQuery({
    queryKey: ["dashboard-low-stock", branchId],
    queryFn: async () =>
      (await apiClient.get<BranchInventoryItem[]>(`/branches/${branchId}/inventory?low_stock_only=true`)).data,
    enabled: !!branchId,
  });

  const { data: expiringBatches = [] } = useQuery({
    queryKey: ["dashboard-expiring", branchId],
    queryFn: async () =>
      (await apiClient.get<InventoryBatch[]>(`/branches/${branchId}/batches?expiring_within_days=30`)).data,
    enabled: !!branchId,
  });

  const { data: purchaseOrders = [] } = useQuery({
    queryKey: ["dashboard-pos", branchId],
    queryFn: async () => (await apiClient.get<PurchaseOrder[]>(`/branches/${branchId}/purchase-orders`)).data,
    enabled: !!branchId,
  });

  const { data: intelligence } = useQuery({
    queryKey: ["branch-intelligence", branchId],
    queryFn: async () => (await apiClient.get<BranchIntelligence>(`/reports/branches/${branchId}/intelligence`)).data,
    enabled: !!branchId,
  });

  if (branchError) {
    return <ErrorState message={getApiErrorMessage(branchErrObj)} onRetry={() => refetchBranch()} />;
  }

  const summary = branchDash?.summary;

  return (
    <div className="space-y-6">
      {/* Super Admin Consolidated Strip */}
      {isSuperAdmin && (
        <section className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#172B45]">Enterprise 4-Branch Overview</h2>
              <p className="text-xs text-slate-500">Aggregated live metrics across all supermarket locations</p>
            </div>
            <Badge tone="info">Super Admin Consolidated</Badge>
          </div>

          {superLoading ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {[1, 2, 3, 4].map((i) => (
                <Skeleton key={i} className="h-24" />
              ))}
            </div>
          ) : superError ? (
            <ErrorState message={getApiErrorMessage(superErrObj)} onRetry={() => refetchSuper()} />
          ) : superDash ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <KpiCard
                label="Consolidated Stock Value"
                value={formatCurrency(superDash.consolidated_cost_value)}
                subtext={`Retail potential: ${formatCurrency(superDash.consolidated_retail_value)}`}
                icon={<Warehouse className="h-4 w-4" />}
                accentClass="bg-[#101C32]/10 text-[#101C32]"
              />
              <KpiCard
                label="Enterprise 30-Day Sales"
                value={formatCurrency(superDash.total_sales_30d)}
                subtext={`30d Purchases: ${formatCurrency(superDash.total_purchases_30d)}`}
                icon={<DollarSign className="h-4 w-4" />}
                accentClass="bg-emerald-50 text-[#087F5B]"
              />
              <KpiCard
                label="Active Catalog SKUs"
                value={superDash.total_active_products}
                subtext={`${superDash.total_low_stock_alerts} low stock · ${superDash.total_expiring_alerts} expiring`}
                icon={<ClipboardList className="h-4 w-4" />}
                accentClass="bg-sky-50 text-sky-700"
              />
              <KpiCard
                label="Pending Transfers & Sync"
                value={`${superDash.pending_transfers_count} active`}
                subtext={`${superDash.unhealthy_integrations_count} integration error(s)`}
                icon={<RefreshCw className="h-4 w-4" />}
                statusLabel={superDash.unhealthy_integrations_count === 0 ? "Healthy" : "Attention"}
                statusTone={superDash.unhealthy_integrations_count === 0 ? "success" : "danger"}
                accentClass="bg-amber-50 text-amber-700"
              />
            </div>
          ) : null}
        </section>
      )}

      {/* Selected Branch 6 KPI Cards */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-[#172B45]">
              {summary ? `${summary.branch_code} · ${summary.branch_name}` : "Active Branch KPIs"}
            </h2>
            <p className="text-xs text-slate-500">Live branch inventory, sales, expiry, and procurement snapshot</p>
          </div>
          {summary?.sync_delayed && (
            <Badge tone="warning">
              <RefreshCw className="h-3 w-3" />
              Billing sync delayed or unconfigured
            </Badge>
          )}
        </div>

        {branchLoading ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <Skeleton key={i} className="h-24" />
            ))}
          </div>
        ) : summary ? (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            <KpiCard
              label="Total Branch Valuation"
              value={formatCurrency(summary.stock_cost_value)}
              subtext={`Retail: ${formatCurrency(summary.stock_retail_value)}`}
              icon={<Warehouse className="h-4 w-4" />}
              accentClass="bg-[#101C32]/10 text-[#101C32]"
            />
            <KpiCard
              label="30-Day Sales"
              value={formatCurrency(summary.sales_revenue_30d)}
              subtext={`Purchases: ${formatCurrency(summary.purchase_spend_30d)}`}
              icon={<TrendingUp className="h-4 w-4" />}
              accentClass="bg-emerald-50 text-[#087F5B]"
            />
            <KpiCard
              label="Low Stock SKUs"
              value={summary.low_stock_count}
              subtext={`Of ${summary.active_products} active SKUs`}
              icon={<AlertTriangle className="h-4 w-4" />}
              statusLabel={summary.low_stock_count > 0 ? "Reorder" : "OK"}
              statusTone={summary.low_stock_count > 0 ? "warning" : "success"}
              accentClass="bg-amber-50 text-amber-700"
            />
            <KpiCard
              label="Out-of-Stock SKUs"
              value={summary.out_of_stock_count}
              subtext="Zero available qty"
              icon={<PackageX className="h-4 w-4" />}
              statusLabel={summary.out_of_stock_count > 0 ? "Critical" : "None"}
              statusTone={summary.out_of_stock_count > 0 ? "danger" : "success"}
              accentClass="bg-rose-50 text-rose-600"
            />
            <KpiCard
              label="Expiring Products"
              value={summary.expiring_soon_count}
              subtext="Within next 15 days"
              icon={<CalendarClock className="h-4 w-4" />}
              statusLabel={summary.expiring_soon_count > 0 ? "Review" : "Clear"}
              statusTone={summary.expiring_soon_count > 0 ? "warning" : "neutral"}
              accentClass="bg-amber-50 text-amber-700"
            />
            <KpiCard
              label="Open Purchase Orders"
              value={summary.open_purchase_orders}
              subtext={`${summary.pending_transfers_in} in · ${summary.pending_transfers_out} out transfers`}
              icon={<ShoppingCart className="h-4 w-4" />}
              accentClass="bg-sky-50 text-sky-700"
            />
          </div>
        ) : null}
      </section>

      {/* Analytics Charts */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Daily Billed Sales (Last 30 Days)</CardTitle>
            <Badge tone="neutral">Actual POS Transactions</Badge>
          </CardHeader>
          <CardContent className="h-64">
            {branchLoading ? (
              <Skeleton className="h-full" />
            ) : !branchDash || branchDash.daily_sales.length === 0 ? (
              <EmptyState
                title="No sales recorded yet"
                description="Completed bills received through the branch billing integration appear here."
              />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={branchDash.daily_sales.map((d) => ({ ...d, revenueNum: Number(d.revenue) }))}>
                  <defs>
                    <linearGradient id="salesFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#087F5B" stopOpacity={0.25} />
                      <stop offset="95%" stopColor="#087F5B" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                  <Tooltip formatter={(val: number) => formatCurrency(val)} />
                  <Area
                    type="monotone"
                    dataKey="revenueNum"
                    name="Sales Revenue"
                    stroke="#087F5B"
                    strokeWidth={2}
                    fill="url(#salesFill)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>

        {isSuperAdmin && superDash ? (
          <Card>
            <CardHeader>
              <CardTitle>Branch Performance Comparison</CardTitle>
              <Badge tone="info">Stock Cost vs 30d Sales</Badge>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={superDash.branches.map((b) => ({
                    branch: b.branch_code,
                    stockValue: Number(b.stock_cost_value),
                    sales30d: Number(b.sales_revenue_30d),
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="branch" tick={{ fontSize: 11, fill: "#64748B" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                  <Tooltip formatter={(val: number) => formatCurrency(val)} />
                  <Bar dataKey="stockValue" name="Stock Value" fill="#101C32" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="sales30d" name="30d Sales" fill="#087F5B" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardHeader>
              <CardTitle>Inventory Overview by Category</CardTitle>
              <Badge tone="neutral">Cost Valuation</Badge>
            </CardHeader>
            <CardContent className="h-64">
              {!branchDash || branchDash.category_stock.length === 0 ? (
                <EmptyState title="No active inventory" description="Add products and stock to view category distribution." />
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={branchDash.category_stock.map((c) => ({
                      category: c.category_name,
                      costValue: Number(c.cost_value),
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="category" tick={{ fontSize: 11, fill: "#64748B" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                    <Tooltip formatter={(val: number) => formatCurrency(val)} />
                    <Bar dataKey="costValue" name="Cost Value" fill="#101C32" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        )}
      </section>

      {/* Operational Widgets Grid */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Recent Inventory Movements */}
        <Card>
          <CardHeader>
            <CardTitle>Recent Inventory Movements</CardTitle>
            <Link to="/inventory" className="inline-flex items-center gap-1 text-xs font-medium text-[#087F5B] hover:underline">
              Full Ledger <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {!recentMovements || recentMovements.items.length === 0 ? (
              <EmptyState title="No movements recorded" description="Opening stock, purchases, sales, and transfers appear here." />
            ) : (
              <div className="divide-y divide-slate-100">
                {recentMovements.items.map((mv) => (
                  <div key={mv.id} className="flex items-center justify-between gap-3 px-5 py-3 text-xs">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <Badge tone={Number(mv.quantity_change) >= 0 ? "success" : "warning"}>{mv.movement_type}</Badge>
                        <span className="truncate font-medium text-[#172B45]">{mv.reference_id}</span>
                      </div>
                      <p className="mt-1 truncate text-slate-500">{mv.reason || mv.reference_type}</p>
                    </div>
                    <div className="shrink-0 text-right">
                      <p className="font-semibold text-[#172B45]">
                        {Number(mv.quantity_change) > 0 ? `+${formatNumber(mv.quantity_change)}` : formatNumber(mv.quantity_change)}
                      </p>
                      <p className="text-[11px] text-slate-400">{formatDateTime(mv.created_at)}</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Low Stock Alerts */}
        <Card>
          <CardHeader>
            <CardTitle>Low Stock & Out-of-Stock Alerts</CardTitle>
            <Link to="/inventory" className="inline-flex items-center gap-1 text-xs font-medium text-[#087F5B] hover:underline">
              Manage Stock <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {lowStockItems.length === 0 ? (
              <EmptyState title="Stock levels healthy" description="No SKUs are below their minimum threshold." />
            ) : (
              <div className="divide-y divide-slate-100">
                {lowStockItems.slice(0, 6).map((item) => (
                  <div key={item.id} className="flex items-center justify-between gap-3 px-5 py-3 text-xs">
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-[#172B45]">{item.product_name}</p>
                      <p className="text-slate-500">
                        {item.sku} · Min level {formatNumber(item.minimum_stock_level)} {item.unit_of_measure}
                      </p>
                    </div>
                    <Badge tone={item.is_out_of_stock ? "danger" : "warning"}>
                      {formatNumber(item.available_quantity)} {item.unit_of_measure}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Expiring Products */}
        <Card>
          <CardHeader>
            <CardTitle>Expiring Batches (Next 30 Days)</CardTitle>
            <Link to="/inventory?tab=batches" className="inline-flex items-center gap-1 text-xs font-medium text-[#087F5B] hover:underline">
              FEFO Batches <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {expiringBatches.length === 0 ? (
              <EmptyState title="No imminent expiries" description="No active batches expire within the next 30 days." />
            ) : (
              <div className="divide-y divide-slate-100">
                {expiringBatches.slice(0, 6).map((b) => (
                  <div key={b.id} className="flex items-center justify-between gap-3 px-5 py-3 text-xs">
                    <div>
                      <p className="font-semibold text-[#172B45]">{b.batch_number}</p>
                      <p className="text-slate-500">Expires {formatDate(b.expiry_date)}</p>
                    </div>
                    <div className="text-right">
                      <Badge tone={b.status === "EXPIRED" ? "danger" : "warning"}>{b.status}</Badge>
                      <p className="mt-1 text-[11px] text-slate-500">{formatNumber(b.remaining_quantity)} left</p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Recent Purchase Orders */}
        <Card>
          <CardHeader>
            <CardTitle>Recent Purchase Orders</CardTitle>
            <Link to="/purchasing" className="inline-flex items-center gap-1 text-xs font-medium text-[#087F5B] hover:underline">
              All Orders <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {purchaseOrders.length === 0 ? (
              <EmptyState title="No purchase orders" description="Create draft or approved purchase orders from Suppliers & Purchases." />
            ) : (
              <div className="divide-y divide-slate-100">
                {purchaseOrders.slice(0, 6).map((po) => (
                  <div key={po.id} className="flex items-center justify-between gap-3 px-5 py-3 text-xs">
                    <div>
                      <p className="font-semibold text-[#172B45]">{po.po_number}</p>
                      <p className="text-slate-500">Order date {formatDate(po.order_date)}</p>
                    </div>
                    <div className="text-right">
                      <p className="font-semibold text-[#172B45]">{formatCurrency(po.total_amount)}</p>
                      <Badge tone={po.status === "RECEIVED" ? "success" : po.status === "DRAFT" ? "neutral" : "info"}>
                        {po.status}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </section>

      {/* Branch Performance Summary Table (Super Admin) */}
      {isSuperAdmin && superDash && (
        <Card>
          <CardHeader>
            <CardTitle>Branch Performance Summary</CardTitle>
            <Link to="/branches" className="inline-flex items-center gap-1 text-xs font-medium text-[#087F5B] hover:underline">
              Branch Details <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-3">Branch</th>
                    <th className="px-5 py-3">Active SKUs</th>
                    <th className="px-5 py-3">Stock Cost Value</th>
                    <th className="px-5 py-3">30d Sales</th>
                    <th className="px-5 py-3">Low / Out</th>
                    <th className="px-5 py-3">Billing Sync</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {superDash.branches.map((b) => (
                    <tr key={b.branch_id} className="hover:bg-slate-50">
                      <td className="px-5 py-3 font-semibold text-[#172B45]">
                        {b.branch_code} — {b.branch_name}
                      </td>
                      <td className="px-5 py-3">{b.active_products}</td>
                      <td className="px-5 py-3 font-medium">{formatCurrency(b.stock_cost_value)}</td>
                      <td className="px-5 py-3 font-medium text-[#087F5B]">{formatCurrency(b.sales_revenue_30d)}</td>
                      <td className="px-5 py-3">
                        {b.low_stock_count} / {b.out_of_stock_count}
                      </td>
                      <td className="px-5 py-3">
                        <Badge tone={b.integration_status === "ACTIVE" && !b.sync_delayed ? "success" : "warning"}>
                          {b.integration_status}
                          {b.sync_delayed ? " · Delayed" : ""}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Advisory Intelligence Panel */}
      {intelligence && (
        <Card className="border-sky-200/80 bg-sky-50/30">
          <CardHeader>
            <div className="flex items-center gap-2">
              <BrainCircuit className="h-4 w-4 text-sky-700" />
              <CardTitle>Advisory Inventory Intelligence</CardTitle>
            </div>
            <Badge tone="info">Advisory Only · Requires Approval</Badge>
          </CardHeader>
          <CardContent className="space-y-4">
            <p className="text-xs text-slate-600">{intelligence.methodology_note}</p>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Reorder Guidance ({intelligence.reorder_recommendations.length})
                </h4>
                {intelligence.reorder_recommendations.length === 0 ? (
                  <p className="text-xs text-slate-500">No reorder alerts triggered.</p>
                ) : (
                  <div className="space-y-2">
                    {intelligence.reorder_recommendations.slice(0, 4).map((r) => (
                      <div key={r.branch_product_id} className="rounded-lg border border-sky-200 bg-white p-3 text-xs">
                        <div className="flex items-center justify-between font-semibold text-[#172B45]">
                          <span>
                            {r.product_name} ({r.sku})
                          </span>
                          <span className="text-[#087F5B]">+{formatNumber(r.recommended_order_qty)}</span>
                        </div>
                        <p className="mt-1 text-slate-500">{r.reason}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              <div>
                <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Unusual Stock Adjustments ({intelligence.unusual_adjustments.length})
                </h4>
                {intelligence.unusual_adjustments.length === 0 ? (
                  <p className="text-xs text-slate-500">No anomalous adjustments detected in 30 days.</p>
                ) : (
                  <div className="space-y-2">
                    {intelligence.unusual_adjustments.slice(0, 4).map((u) => (
                      <div key={u.movement_id} className="rounded-lg border border-amber-200 bg-white p-3 text-xs">
                        <p className="font-semibold text-[#172B45]">
                          {u.movement_type} ({formatNumber(u.quantity_change)})
                        </p>
                        <p className="mt-1 text-slate-500">{u.reason || "No reason provided"}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
