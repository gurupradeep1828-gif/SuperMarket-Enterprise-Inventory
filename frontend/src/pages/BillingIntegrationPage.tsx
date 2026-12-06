import { useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CheckCircle2, Eye, Plus, Receipt, RefreshCw, ShieldCheck } from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { toast } from "@/stores/toastStore";
import type {
  BillingEvent,
  BillingIntegration,
  BillingReconciliationReport,
  BranchProduct,
  ExternalProductMapping,
  PaginatedResponse,
  SalesTransaction,
} from "@/types/api";
import { KpiCard } from "@/components/ui/KpiCard";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  FormField,
  Input,
  Select,
  Tabs,
} from "@/components/ui/primitives";
import { Modal } from "@/components/ui/Modal";
import { formatCurrency, formatDateTime, formatNumber } from "@/utils/cn";

interface OutletCtx {
  branchId: string;
  isOnline: boolean;
}

export function BillingIntegrationPage() {
  const { branchId, isOnline } = useOutletContext<OutletCtx>();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState("sales");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [detailTx, setDetailTx] = useState<SalesTransaction | null>(null);

  const [integModal, setIntegModal] = useState(false);
  const [mapModal, setMapModal] = useState(false);
  const [providerName, setProviderName] = useState("");
  const [apiBaseUrl, setApiBaseUrl] = useState("https://");
  const [authType, setAuthType] = useState<"HMAC_SHA256" | "API_KEY" | "OAUTH2" | "BASIC">("HMAC_SHA256");
  const [webhookSecret, setWebhookSecret] = useState("");
  const [extProdId, setExtProdId] = useState("");
  const [branchProdId, setBranchProdId] = useState("");

  const { data: integrations = [] } = useQuery({
    queryKey: ["integrations", branchId],
    queryFn: async () => (await apiClient.get<BillingIntegration[]>(`/branches/${branchId}/integrations`)).data,
    enabled: !!branchId,
  });

  const activeInteg = integrations[0];

  const { data: sales = [] } = useQuery({
    queryKey: ["branch-sales", branchId],
    queryFn: async () => (await apiClient.get<SalesTransaction[]>(`/branches/${branchId}/sales`)).data,
    enabled: !!branchId,
  });

  const { data: salesSeries = [] } = useQuery({
    queryKey: ["branch-sales-series", branchId],
    queryFn: async () =>
      (await apiClient.get<{ period: string; revenue: string; transactions: number }[]>(`/reports/sales?branch_id=${branchId}`)).data,
    enabled: !!branchId,
  });

  const { data: mappings = [] } = useQuery({
    queryKey: ["integration-mappings", activeInteg?.id],
    queryFn: async () => (await apiClient.get<ExternalProductMapping[]>(`/integrations/${activeInteg.id}/mappings`)).data,
    enabled: !!activeInteg,
  });

  const { data: events = [] } = useQuery({
    queryKey: ["integration-events", activeInteg?.id],
    queryFn: async () => (await apiClient.get<BillingEvent[]>(`/integrations/${activeInteg.id}/events`)).data,
    enabled: !!activeInteg,
  });

  const { data: reconciliation } = useQuery({
    queryKey: ["integration-recon", activeInteg?.id],
    queryFn: async () =>
      (await apiClient.get<BillingReconciliationReport>(`/integrations/${activeInteg.id}/reconciliation`)).data,
    enabled: !!activeInteg,
  });

  const { data: catalog } = useQuery({
    queryKey: ["branch-products", branchId],
    queryFn: async () =>
      (await apiClient.get<PaginatedResponse<BranchProduct>>(`/branches/${branchId}/products?page_size=200`)).data,
    enabled: !!branchId,
  });

  const filteredSales = useMemo(() => {
    return sales.filter((s) => {
      const txDay = s.transaction_date.slice(0, 10);
      if (dateFrom && txDay < dateFrom) return false;
      if (dateTo && txDay > dateTo) return false;
      return true;
    });
  }, [sales, dateFrom, dateTo]);

  const totalSalesAmount = useMemo(
    () =>
      filteredSales
        .filter((s) => s.status === "COMPLETED" || s.status === "PARTIALLY_RETURNED")
        .reduce((acc, s) => acc + Number(s.total), 0),
    [filteredSales]
  );

  const createInteg = useMutation({
    mutationFn: async () =>
      apiClient.post(`/branches/${branchId}/integrations`, {
        provider_name: providerName,
        api_base_url: apiBaseUrl,
        authentication_type: authType,
        webhook_secret: webhookSecret,
      }),
    onSuccess: () => {
      toast.success("Billing integration configured");
      queryClient.invalidateQueries({ queryKey: ["integrations", branchId] });
      setIntegModal(false);
      setWebhookSecret("");
    },
    onError: (err) => toast.error("Integration setup failed", getApiErrorMessage(err)),
  });

  const createMapping = useMutation({
    mutationFn: async () =>
      apiClient.post(`/integrations/${activeInteg!.id}/mappings`, {
        external_product_id: extProdId,
        branch_product_id: branchProdId,
      }),
    onSuccess: () => {
      toast.success("External product mapped");
      queryClient.invalidateQueries({ queryKey: ["integration-mappings", activeInteg?.id] });
      setMapModal(false);
      setExtProdId("");
    },
    onError: (err) => toast.error("Mapping failed", getApiErrorMessage(err)),
  });

  const retryEvent = useMutation({
    mutationFn: async (eventId: string) => apiClient.post(`/integrations/${activeInteg!.id}/events/${eventId}/retry`),
    onSuccess: () => {
      toast.success("Event reprocessed");
      queryClient.invalidateQueries({ queryKey: ["integration-events", activeInteg?.id] });
      queryClient.invalidateQueries({ queryKey: ["integration-recon", activeInteg?.id] });
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      queryClient.invalidateQueries({ queryKey: ["branch-sales", branchId] });
    },
    onError: (err) => toast.error("Retry failed", getApiErrorMessage(err)),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[#172B45]">Sales & Existing Billing Integration</h2>
          <p className="text-xs text-slate-500">
            Webhook inbox, external POS product mapping, and automated sales-to-inventory reconciliation.
          </p>
        </div>
        <div className="flex gap-2">
          {!activeInteg && (
            <Button disabled={!isOnline || !branchId} onClick={() => setIntegModal(true)}>
              <Plus className="h-4 w-4" />
              Connect Billing API
            </Button>
          )}
          {activeInteg && (
            <Button disabled={!isOnline} onClick={() => setMapModal(true)}>
              <Plus className="h-4 w-4" />
              Map External Product
            </Button>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Filtered Billed Sales"
          value={formatCurrency(totalSalesAmount)}
          icon={<Receipt className="h-4 w-4" />}
          accentClass="bg-emerald-50 text-[#087F5B]"
        />
        <KpiCard
          label="Transactions"
          value={filteredSales.length}
          icon={<CheckCircle2 className="h-4 w-4" />}
          accentClass="bg-[#101C32]/10 text-[#101C32]"
        />
        <KpiCard
          label="Billing Connector"
          value={activeInteg ? activeInteg.provider_name : "Unconfigured"}
          statusLabel={activeInteg?.status ?? "NONE"}
          statusTone={activeInteg?.status === "ACTIVE" ? "success" : "warning"}
          icon={<ShieldCheck className="h-4 w-4" />}
        />
        <KpiCard
          label="Ledger Reconciliation"
          value={reconciliation ? (reconciliation.is_reconciled ? "Reconciled" : "Mismatch") : "—"}
          subtext={reconciliation ? `Discrepancy: ${reconciliation.discrepancy_units} units` : "Connect POS to track"}
          statusTone={reconciliation?.is_reconciled ? "success" : "warning"}
          icon={<RefreshCw className="h-4 w-4" />}
        />
      </div>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "sales", label: "Sales History & Chart", count: filteredSales.length },
          { id: "integration", label: "Billing API & Event Inbox", count: events.length },
        ]}
      />

      {tab === "sales" && (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Daily Sales Trend</CardTitle>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="w-36" aria-label="From date" />
                <span className="text-slate-400">to</span>
                <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="w-36" aria-label="To date" />
              </div>
            </CardHeader>
            <CardContent className="h-56">
              {salesSeries.length === 0 ? (
                <EmptyState title="No billed sales data" description="Sales transactions synced from branch POS appear here." />
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={salesSeries.map((s) => ({ ...s, revNum: Number(s.revenue) }))}>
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

          <Card>
            <CardHeader>
              <CardTitle>Sales Transactions ({filteredSales.length})</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              {filteredSales.length === 0 ? (
                <EmptyState title="No transactions in selected range" description="Adjust date filters or verify POS webhook sync." />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-3">Invoice / Ext Bill #</th>
                        <th className="px-4 py-3">Date</th>
                        <th className="px-4 py-3">Subtotal</th>
                        <th className="px-4 py-3">Tax</th>
                        <th className="px-4 py-3">Total</th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3 text-right">Details</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredSales.map((s) => (
                        <tr key={s.id} className="hover:bg-slate-50">
                          <td className="px-4 py-3 font-semibold text-[#172B45]">{s.external_transaction_id}</td>
                          <td className="px-4 py-3 text-slate-500">{formatDateTime(s.transaction_date)}</td>
                          <td className="px-4 py-3">{formatCurrency(s.subtotal)}</td>
                          <td className="px-4 py-3">{formatCurrency(s.tax)}</td>
                          <td className="px-4 py-3 font-semibold text-[#087F5B]">{formatCurrency(s.total)}</td>
                          <td className="px-4 py-3">
                            <Badge tone={s.status === "COMPLETED" ? "success" : s.status === "FAILED" ? "danger" : "warning"}>
                              {s.status}
                            </Badge>
                          </td>
                          <td className="px-4 py-3 text-right">
                            <Button size="sm" variant="ghost" onClick={() => setDetailTx(s)}>
                              <Eye className="h-3.5 w-3.5" />
                            </Button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "integration" && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Integration Endpoint & Product Mappings ({mappings.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {activeInteg ? (
                <>
                  <div className="rounded-lg bg-[#F4F6F9] p-3">
                    <p className="font-semibold text-[#172B45]">
                      {activeInteg.provider_name} ({activeInteg.authentication_type})
                    </p>
                    <p className="mt-1 break-all font-mono text-[11px] text-slate-600">
                      POST /api/v1/integrations/{activeInteg.id}/webhooks/sales
                    </p>
                    <p className="mt-1 text-slate-500">
                      Last Sync: {formatDateTime(activeInteg.last_successful_sync)}
                    </p>
                  </div>
                  <div className="max-h-56 space-y-1.5 overflow-y-auto">
                    {mappings.map((m) => (
                      <div key={m.id} className="flex justify-between rounded border border-slate-100 px-3 py-2">
                        <span className="font-mono font-medium">{m.external_product_id}</span>
                        <span className="text-slate-500">{m.branch_product_id.slice(0, 8)}...</span>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <EmptyState title="No billing integration" description="Connect your branch's existing POS/billing webhook." />
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Transactional Event Inbox ({events.length})</CardTitle>
            </CardHeader>
            <CardContent className="p-0">
              {events.length === 0 ? (
                <EmptyState title="No webhook events received" description="Incoming signed POS events appear here." />
              ) : (
                <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                  {events.map((ev) => (
                    <div key={ev.id} className="flex items-center justify-between gap-2 px-4 py-3 text-xs">
                      <div className="min-w-0">
                        <p className="font-semibold text-[#172B45]">
                          {ev.event_type} · {ev.external_event_id}
                        </p>
                        {ev.error_message && <p className="mt-0.5 truncate text-rose-600">{ev.error_message}</p>}
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={ev.processing_status === "PROCESSED" ? "success" : "danger"}>
                          {ev.processing_status}
                        </Badge>
                        {ev.processing_status === "FAILED" && (
                          <Button size="sm" variant="outline" disabled={!isOnline} onClick={() => retryEvent.mutate(ev.id)}>
                            <RefreshCw className="h-3 w-3" />
                            Retry
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Transaction Detail Modal */}
      <Modal open={!!detailTx} onClose={() => setDetailTx(null)} title={`Invoice ${detailTx?.external_transaction_id ?? ""}`} size="lg">
        {detailTx && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-lg bg-[#F4F6F9] p-3.5 sm:grid-cols-4">
              <div>
                <p className="text-slate-500">Status</p>
                <p className="font-semibold">{detailTx.status}</p>
              </div>
              <div>
                <p className="text-slate-500">Discount</p>
                <p className="font-semibold">{formatCurrency(detailTx.discount)}</p>
              </div>
              <div>
                <p className="text-slate-500">Tax</p>
                <p className="font-semibold">{formatCurrency(detailTx.tax)}</p>
              </div>
              <div>
                <p className="text-slate-500">Total</p>
                <p className="font-semibold text-[#087F5B]">{formatCurrency(detailTx.total)}</p>
              </div>
            </div>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left">
                <thead className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">External Item</th>
                    <th className="px-3 py-2">Qty</th>
                    <th className="px-3 py-2">Returned</th>
                    <th className="px-3 py-2">Unit Price</th>
                    <th className="px-3 py-2">Final Amount</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {detailTx.items.map((it) => (
                    <tr key={it.id}>
                      <td className="px-3 py-2 font-mono">{it.external_product_id}</td>
                      <td className="px-3 py-2">{formatNumber(it.quantity)}</td>
                      <td className="px-3 py-2">{formatNumber(it.returned_quantity)}</td>
                      <td className="px-3 py-2">{formatCurrency(it.unit_price)}</td>
                      <td className="px-3 py-2 font-semibold">{formatCurrency(it.final_amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>

      <Modal open={integModal} onClose={() => setIntegModal(false)} title="Configure Billing Software API" size="sm">
        <div className="space-y-3">
          <FormField label="Provider Name" required>
            <Input placeholder="e.g. MargPOS / GenericPOS" value={providerName} onChange={(e) => setProviderName(e.target.value)} />
          </FormField>
          <FormField label="API Base URL" required>
            <Input value={apiBaseUrl} onChange={(e) => setApiBaseUrl(e.target.value)} />
          </FormField>
          <FormField label="Authentication Type">
            <Select value={authType} onChange={(e) => setAuthType(e.target.value as typeof authType)}>
              <option value="HMAC_SHA256">HMAC_SHA256</option>
              <option value="API_KEY">API_KEY</option>
              <option value="OAUTH2">OAUTH2</option>
              <option value="BASIC">BASIC</option>
            </Select>
          </FormField>
          <FormField label="Webhook Secret (Min 16 chars)" required>
            <Input type="password" value={webhookSecret} onChange={(e) => setWebhookSecret(e.target.value)} />
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setIntegModal(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || webhookSecret.length < 16 || !providerName.trim()} onClick={() => createInteg.mutate()}>
              Save Integration
            </Button>
          </div>
        </div>
      </Modal>

      <Modal open={mapModal} onClose={() => setMapModal(false)} title="Map External Billing Product" size="sm">
        <div className="space-y-3">
          <FormField label="External Billing Product ID" required>
            <Input value={extProdId} onChange={(e) => setExtProdId(e.target.value)} placeholder="POS-ITEM-101" />
          </FormField>
          <FormField label="Branch Catalog Product" required>
            <Select value={branchProdId} onChange={(e) => setBranchProdId(e.target.value)}>
              <option value="">Select branch product...</option>
              {(catalog?.items ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.sku} — {p.product_name}
                </option>
              ))}
            </Select>
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setMapModal(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || !extProdId.trim() || !branchProdId} onClick={() => createMapping.mutate()}>
              Save Mapping
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
