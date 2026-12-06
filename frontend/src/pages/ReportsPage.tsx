import { useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Download } from "lucide-react";
import { apiClient } from "@/services/api";
import type {
  BranchDashboard,
  BranchIntelligence,
  BranchSummary,
  InventoryMovement,
  PaginatedResponse,
  PurchaseOrder,
  StockAgeingBucket,
} from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  Input,
  Skeleton,
  Tabs,
} from "@/components/ui/primitives";
import { downloadCsv, formatCurrency, formatDate, formatDateTime, formatNumber } from "@/utils/cn";

interface OutletCtx {
  branchId: string;
}

export function ReportsPage() {
  const { branchId } = useOutletContext<OutletCtx>();
  const [tab, setTab] = useState("sales");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const { data: branchDash, isLoading: dashLoading } = useQuery({
    queryKey: ["branch-dashboard", branchId],
    queryFn: async () => (await apiClient.get<BranchDashboard>(`/reports/branches/${branchId}/dashboard`)).data,
    enabled: !!branchId,
  });

  const { data: branchSummaries = [] } = useQuery({
    queryKey: ["branch-summaries"],
    queryFn: async () => (await apiClient.get<BranchSummary[]>("/reports/branch-summary")).data,
  });

  const { data: ageing = [] } = useQuery({
    queryKey: ["branch-ageing", branchId],
    queryFn: async () => (await apiClient.get<StockAgeingBucket[]>(`/branches/${branchId}/inventory/ageing`)).data,
    enabled: !!branchId && tab === "inventory",
  });

  const { data: intelligence } = useQuery({
    queryKey: ["branch-intelligence", branchId],
    queryFn: async () => (await apiClient.get<BranchIntelligence>(`/reports/branches/${branchId}/intelligence`)).data,
    enabled: !!branchId && tab === "inventory",
  });

  const { data: movements } = useQuery({
    queryKey: ["report-movements", branchId],
    queryFn: async () =>
      (await apiClient.get<PaginatedResponse<InventoryMovement>>(`/branches/${branchId}/inventory/movements?page_size=100`)).data,
    enabled: !!branchId && tab === "movements",
  });

  const { data: purchaseOrders = [] } = useQuery({
    queryKey: ["report-pos", branchId],
    queryFn: async () => (await apiClient.get<PurchaseOrder[]>(`/branches/${branchId}/purchase-orders`)).data,
    enabled: !!branchId && tab === "purchases",
  });

  const filteredSales = useMemo(() => {
    const list = branchDash?.daily_sales ?? [];
    return list.filter((pt) => {
      if (dateFrom && pt.period < dateFrom) return false;
      if (dateTo && pt.period > dateTo) return false;
      return true;
    });
  }, [branchDash?.daily_sales, dateFrom, dateTo]);

  const filteredMovements = useMemo(() => {
    return (movements?.items ?? []).filter((m) => {
      const day = m.created_at.slice(0, 10);
      if (dateFrom && day < dateFrom) return false;
      if (dateTo && day > dateTo) return false;
      return true;
    });
  }, [movements?.items, dateFrom, dateTo]);

  const filteredPos = useMemo(() => {
    return purchaseOrders.filter((po) => {
      if (dateFrom && po.order_date < dateFrom) return false;
      if (dateTo && po.order_date > dateTo) return false;
      return true;
    });
  }, [purchaseOrders, dateFrom, dateTo]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[#172B45]">Reports & Analytics</h2>
          <p className="text-xs text-slate-500">
            Operational reports generated directly from live PostgreSQL records with CSV export.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="w-36" aria-label="Filter from date" />
          <span className="text-slate-400">to</span>
          <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="w-36" aria-label="Filter to date" />
        </div>
      </div>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "sales", label: "Sales Reports" },
          { id: "inventory", label: "Inventory & ABC" },
          { id: "branches", label: "Branch Performance" },
          { id: "movements", label: "Stock Movements" },
          { id: "purchases", label: "Purchase Reports" },
        ]}
      />

      {tab === "sales" && (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Daily Sales Breakdown</CardTitle>
              <Button
                size="sm"
                variant="outline"
                disabled={filteredSales.length === 0}
                onClick={() =>
                  downloadCsv(
                    `sales-report-${branchId.slice(0, 6)}.csv`,
                    ["Date", "Transactions", "Revenue"],
                    filteredSales.map((s) => [s.period, s.transactions, s.revenue])
                  )
                }
              >
                <Download className="h-3.5 w-3.5" />
                Export CSV
              </Button>
            </CardHeader>
            <CardContent className="h-60">
              {dashLoading ? (
                <Skeleton className="h-full" />
              ) : filteredSales.length === 0 ? (
                <EmptyState title="No sales data in range" description="Completed billing sales appear here." />
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={filteredSales.map((s) => ({ ...s, revNum: Number(s.revenue) }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="period" tick={{ fontSize: 11, fill: "#64748B" }} />
                    <YAxis tick={{ fontSize: 11, fill: "#64748B" }} />
                    <Tooltip formatter={(v: number) => formatCurrency(v)} />
                    <Bar dataKey="revNum" name="Revenue" fill="#087F5B" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Fast-Moving Products (30d)</CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                {(branchDash?.fast_moving_products ?? []).length === 0 ? (
                  <EmptyState title="No product velocity data" />
                ) : (
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Product</th>
                        <th className="px-4 py-2.5">Units Sold</th>
                        <th className="px-4 py-2.5">Revenue</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {branchDash!.fast_moving_products.map((p) => (
                        <tr key={p.branch_product_id}>
                          <td className="px-4 py-2.5 font-medium">{p.product_name}</td>
                          <td className="px-4 py-2.5">{formatNumber(p.units_sold_30d)}</td>
                          <td className="px-4 py-2.5 font-semibold text-[#087F5B]">{formatCurrency(p.revenue_30d)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Slow-Moving Products (30d)</CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                {(branchDash?.slow_moving_products ?? []).length === 0 ? (
                  <EmptyState title="No slow-moving data" />
                ) : (
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-2.5">Product</th>
                        <th className="px-4 py-2.5">Units Sold</th>
                        <th className="px-4 py-2.5">Available Stock</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {branchDash!.slow_moving_products.map((p) => (
                        <tr key={p.branch_product_id}>
                          <td className="px-4 py-2.5 font-medium">{p.product_name}</td>
                          <td className="px-4 py-2.5">{formatNumber(p.units_sold_30d)}</td>
                          <td className="px-4 py-2.5">{formatNumber(p.available_quantity)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {tab === "inventory" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Stock Ageing Report ({ageing.length})</CardTitle>
              <Button
                size="sm"
                variant="outline"
                disabled={ageing.length === 0}
                onClick={() =>
                  downloadCsv(
                    `stock-ageing-${branchId.slice(0, 6)}.csv`,
                    ["SKU", "Product", "Available Qty", "Days Since Movement", "Bucket", "Cost Value"],
                    ageing.map((a) => [a.sku, a.product_name, a.available_quantity, a.days_since_last_movement, a.ageing_bucket, a.cost_value])
                  )
                }
              >
                <Download className="h-3.5 w-3.5" />
                Export CSV
              </Button>
            </CardHeader>
            <CardContent className="p-0">
              {ageing.length === 0 ? (
                <EmptyState title="No positive stock items" />
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">Product</th>
                      <th className="px-4 py-2.5">Qty</th>
                      <th className="px-4 py-2.5">Ageing</th>
                      <th className="px-4 py-2.5">Value</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {ageing.map((a) => (
                      <tr key={a.branch_product_id}>
                        <td className="px-4 py-2.5 font-medium">{a.product_name}</td>
                        <td className="px-4 py-2.5">{formatNumber(a.available_quantity)}</td>
                        <td className="px-4 py-2.5">
                          <Badge tone="neutral">{a.ageing_bucket}</Badge>
                        </td>
                        <td className="px-4 py-2.5 font-semibold">{formatCurrency(a.cost_value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>ABC Revenue Classification (30d)</CardTitle>
              <Badge tone="info">Advisory</Badge>
            </CardHeader>
            <CardContent className="p-0">
              {!intelligence || intelligence.abc_analysis.length === 0 ? (
                <EmptyState title="No ABC items" />
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">SKU</th>
                      <th className="px-4 py-2.5">Product</th>
                      <th className="px-4 py-2.5">Share %</th>
                      <th className="px-4 py-2.5">Class</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {intelligence.abc_analysis.map((item) => (
                      <tr key={item.branch_product_id}>
                        <td className="px-4 py-2.5 font-mono">{item.sku}</td>
                        <td className="px-4 py-2.5 font-medium">{item.product_name}</td>
                        <td className="px-4 py-2.5">{item.revenue_share_pct}%</td>
                        <td className="px-4 py-2.5">
                          <Badge tone={item.abc_class === "A" ? "success" : item.abc_class === "B" ? "info" : "neutral"}>
                            Class {item.abc_class}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "branches" && (
        <Card>
          <CardHeader>
            <CardTitle>Branch Performance Summary</CardTitle>
            <Button
              size="sm"
              variant="outline"
              disabled={branchSummaries.length === 0}
              onClick={() =>
                downloadCsv(
                  "branch-performance.csv",
                  ["Code", "Name", "Active SKUs", "Stock Cost Value", "30d Sales", "30d Purchases", "Low Stock"],
                  branchSummaries.map((b) => [
                    b.branch_code,
                    b.branch_name,
                    b.active_products,
                    b.stock_cost_value,
                    b.sales_revenue_30d,
                    b.purchase_spend_30d,
                    b.low_stock_count,
                  ])
                )
              }
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Branch</th>
                    <th className="px-4 py-3">Active SKUs</th>
                    <th className="px-4 py-3">Stock Cost Value</th>
                    <th className="px-4 py-3">30d Sales</th>
                    <th className="px-4 py-3">30d Purchases</th>
                    <th className="px-4 py-3">Low / Out</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {branchSummaries.map((b) => (
                    <tr key={b.branch_id}>
                      <td className="px-4 py-3 font-semibold text-[#172B45]">
                        {b.branch_code} — {b.branch_name}
                      </td>
                      <td className="px-4 py-3">{b.active_products}</td>
                      <td className="px-4 py-3">{formatCurrency(b.stock_cost_value)}</td>
                      <td className="px-4 py-3 font-semibold text-[#087F5B]">{formatCurrency(b.sales_revenue_30d)}</td>
                      <td className="px-4 py-3">{formatCurrency(b.purchase_spend_30d)}</td>
                      <td className="px-4 py-3">
                        {b.low_stock_count} / {b.out_of_stock_count}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {tab === "movements" && (
        <Card>
          <CardHeader>
            <CardTitle>Stock Movement Report ({filteredMovements.length})</CardTitle>
            <Button
              size="sm"
              variant="outline"
              disabled={filteredMovements.length === 0}
              onClick={() =>
                downloadCsv(
                  `stock-movements-${branchId.slice(0, 6)}.csv`,
                  ["Timestamp", "Type", "Delta", "Previous", "Resulting", "Reference", "Reason"],
                  filteredMovements.map((m) => [
                    m.created_at,
                    m.movement_type,
                    m.quantity_change,
                    m.previous_quantity,
                    m.resulting_quantity,
                    m.reference_id,
                    m.reason,
                  ])
                )
              }
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            {filteredMovements.length === 0 ? (
              <EmptyState title="No movements in selected range" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Date</th>
                      <th className="px-4 py-3">Type</th>
                      <th className="px-4 py-3">Delta</th>
                      <th className="px-4 py-3">Resulting</th>
                      <th className="px-4 py-3">Reference</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredMovements.map((m) => (
                      <tr key={m.id}>
                        <td className="px-4 py-2.5 text-slate-500">{formatDateTime(m.created_at)}</td>
                        <td className="px-4 py-2.5 font-medium">{m.movement_type}</td>
                        <td className="px-4 py-2.5 font-semibold">{formatNumber(m.quantity_change)}</td>
                        <td className="px-4 py-2.5">{formatNumber(m.resulting_quantity)}</td>
                        <td className="px-4 py-2.5 font-mono text-slate-500">{m.reference_id}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {tab === "purchases" && (
        <Card>
          <CardHeader>
            <CardTitle>Purchase Order Report ({filteredPos.length})</CardTitle>
            <Button
              size="sm"
              variant="outline"
              disabled={filteredPos.length === 0}
              onClick={() =>
                downloadCsv(
                  `purchases-${branchId.slice(0, 6)}.csv`,
                  ["PO Number", "Order Date", "Status", "Subtotal", "Tax", "Total"],
                  filteredPos.map((po) => [po.po_number, po.order_date, po.status, po.subtotal, po.tax_amount, po.total_amount])
                )
              }
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </Button>
          </CardHeader>
          <CardContent className="p-0">
            {filteredPos.length === 0 ? (
              <EmptyState title="No purchase orders in range" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">PO Number</th>
                      <th className="px-4 py-3">Date</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Total Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredPos.map((po) => (
                      <tr key={po.id}>
                        <td className="px-4 py-2.5 font-semibold">{po.po_number}</td>
                        <td className="px-4 py-2.5">{formatDate(po.order_date)}</td>
                        <td className="px-4 py-2.5">
                          <Badge tone="info">{po.status}</Badge>
                        </td>
                        <td className="px-4 py-2.5 font-semibold">{formatCurrency(po.total_amount)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
