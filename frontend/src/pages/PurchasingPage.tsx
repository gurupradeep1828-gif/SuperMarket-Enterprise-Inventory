import { useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Eye, PackageCheck, Plus, RotateCcw, Search } from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { toast } from "@/stores/toastStore";
import type { BranchProduct, PaginatedResponse, PurchaseOrder, Supplier } from "@/types/api";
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
  Skeleton,
  Tabs,
} from "@/components/ui/primitives";
import { Modal } from "@/components/ui/Modal";
import { formatCurrency, formatDate, formatNumber } from "@/utils/cn";

interface OutletCtx {
  branchId: string;
  isOnline: boolean;
}

export function PurchasingPage() {
  const { branchId, isOnline } = useOutletContext<OutletCtx>();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState("orders");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const [supModal, setSupModal] = useState(false);
  const [poModal, setPoModal] = useState(false);
  const [detailPo, setDetailPo] = useState<PurchaseOrder | null>(null);
  const [receivePo, setReceivePo] = useState<PurchaseOrder | null>(null);
  const [returnModal, setReturnModal] = useState(false);

  // Supplier form state
  const [supCode, setSupCode] = useState("");
  const [supName, setSupName] = useState("");
  const [supContact, setSupContact] = useState("");
  const [supPhone, setSupPhone] = useState("");
  const [supGstin, setSupGstin] = useState("");
  const [supTerms, setSupTerms] = useState("Net 15");

  // PO form state
  const [poSupplierId, setPoSupplierId] = useState("");
  const [poExpectedDate, setPoExpectedDate] = useState("");
  const [poProductId, setPoProductId] = useState("");
  const [poQty, setPoQty] = useState("10");
  const [poPrice, setPoPrice] = useState("50");
  const [poTax, setPoTax] = useState("5");

  // Goods receipt state
  const [recvItemId, setRecvItemId] = useState("");
  const [recvQty, setRecvQty] = useState("");
  const [recvRejQty, setRecvRejQty] = useState("0");
  const [recvRejReason, setRecvRejReason] = useState("");
  const [recvBatch, setRecvBatch] = useState("");
  const [recvExpiry, setRecvExpiry] = useState("");

  // Purchase return state
  const [retSupplierId, setRetSupplierId] = useState("");
  const [retProdId, setRetProdId] = useState("");
  const [retQty, setRetQty] = useState("1");
  const [retCost, setRetCost] = useState("0");
  const [retReason, setRetReason] = useState("");

  const { data: suppliers = [], isLoading: supLoading } = useQuery({
    queryKey: ["suppliers", branchId],
    queryFn: async () => (await apiClient.get<Supplier[]>(`/branches/${branchId}/suppliers`)).data,
    enabled: !!branchId,
  });

  const { data: pos = [], isLoading: poLoading } = useQuery({
    queryKey: ["purchase-orders", branchId],
    queryFn: async () => (await apiClient.get<PurchaseOrder[]>(`/branches/${branchId}/purchase-orders`)).data,
    enabled: !!branchId,
  });

  const { data: catalog } = useQuery({
    queryKey: ["branch-products", branchId],
    queryFn: async () =>
      (await apiClient.get<PaginatedResponse<BranchProduct>>(`/branches/${branchId}/products?page_size=200`)).data,
    enabled: !!branchId,
  });

  const supplierMap = useMemo(() => new Map(suppliers.map((s) => [s.id, s])), [suppliers]);
  const productMap = useMemo(() => new Map((catalog?.items ?? []).map((p) => [p.id, p])), [catalog?.items]);

  const filteredPos = useMemo(() => {
    const q = search.trim().toLowerCase();
    return pos.filter((po) => {
      if (statusFilter && po.status !== statusFilter) return false;
      if (q) {
        const supNameVal = supplierMap.get(po.supplier_id)?.name ?? "";
        if (!`${po.po_number} ${supNameVal}`.toLowerCase().includes(q)) return false;
      }
      return true;
    });
  }, [pos, statusFilter, search, supplierMap]);

  const createSupplier = useMutation({
    mutationFn: async () =>
      apiClient.post(`/branches/${branchId}/suppliers`, {
        supplier_code: supCode,
        name: supName,
        contact_person: supContact || null,
        phone: supPhone || null,
        gstin: supGstin || null,
        payment_terms: supTerms || null,
      }),
    onSuccess: () => {
      toast.success("Supplier registered");
      queryClient.invalidateQueries({ queryKey: ["suppliers", branchId] });
      setSupModal(false);
      setSupCode("");
      setSupName("");
      setSupContact("");
      setSupPhone("");
      setSupGstin("");
    },
    onError: (err) => toast.error("Supplier creation failed", getApiErrorMessage(err)),
  });

  const createPo = useMutation({
    mutationFn: async () =>
      apiClient.post(`/branches/${branchId}/purchase-orders`, {
        supplier_id: poSupplierId,
        expected_delivery_date: poExpectedDate || null,
        items: [
          {
            branch_product_id: poProductId,
            ordered_quantity: poQty,
            unit_purchase_price: poPrice,
            tax_rate: poTax,
          },
        ],
      }),
    onSuccess: () => {
      toast.success("Draft Purchase Order created");
      queryClient.invalidateQueries({ queryKey: ["purchase-orders", branchId] });
      setPoModal(false);
    },
    onError: (err) => toast.error("PO creation failed", getApiErrorMessage(err)),
  });

  const approvePo = useMutation({
    mutationFn: async (poId: string) => apiClient.post(`/branches/${branchId}/purchase-orders/${poId}/approve`),
    onSuccess: () => {
      toast.success("Purchase Order approved");
      queryClient.invalidateQueries({ queryKey: ["purchase-orders", branchId] });
    },
    onError: (err) => toast.error("Approval failed", getApiErrorMessage(err)),
  });

  const receiveGoods = useMutation({
    mutationFn: async () =>
      apiClient.post(`/branches/${branchId}/purchase-orders/${receivePo!.id}/receive`, {
        items: [
          {
            purchase_order_item_id: recvItemId,
            accepted_quantity: recvQty,
            rejected_quantity: recvRejQty || "0",
            rejection_reason: recvRejReason || null,
            batch_number: recvBatch || null,
            expiry_date: recvExpiry || null,
          },
        ],
      }),
    onSuccess: () => {
      toast.success("Goods received", "Stock and batch records updated.");
      queryClient.invalidateQueries({ queryKey: ["purchase-orders", branchId] });
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      queryClient.invalidateQueries({ queryKey: ["batches", branchId] });
      setReceivePo(null);
      setRecvBatch("");
      setRecvExpiry("");
      setRecvRejQty("0");
      setRecvRejReason("");
    },
    onError: (err) => toast.error("Goods receipt failed", getApiErrorMessage(err)),
  });

  const createReturn = useMutation({
    mutationFn: async () =>
      apiClient.post(`/branches/${branchId}/purchase-returns`, {
        supplier_id: retSupplierId,
        reason: retReason,
        items: [{ branch_product_id: retProdId, quantity: retQty, unit_cost: retCost }],
      }),
    onSuccess: () => {
      toast.success("Purchase return recorded", "Inventory deducted via PURCHASE_RETURN ledger entry.");
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      setReturnModal(false);
      setRetReason("");
    },
    onError: (err) => toast.error("Return failed", getApiErrorMessage(err)),
  });

  const openReceiveModal = (po: PurchaseOrder) => {
    setReceivePo(po);
    const openItem = po.items.find((it) => Number(it.ordered_quantity) > Number(it.received_quantity)) ?? po.items[0];
    if (openItem) {
      setRecvItemId(openItem.id);
      setRecvQty(String(Number(openItem.ordered_quantity) - Number(openItem.received_quantity)));
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[#172B45]">Suppliers & Purchase Management</h2>
          <p className="text-xs text-slate-500">Branch-scoped suppliers, PO approvals, partial/full deliveries, and returns.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={!isOnline || !branchId} onClick={() => setReturnModal(true)}>
            <RotateCcw className="h-4 w-4" />
            Purchase Return
          </Button>
          <Button variant="outline" disabled={!isOnline || !branchId} onClick={() => setSupModal(true)}>
            <Plus className="h-4 w-4" />
            Add Supplier
          </Button>
          <Button disabled={!isOnline || !branchId} onClick={() => setPoModal(true)}>
            <Plus className="h-4 w-4" />
            New Purchase Order
          </Button>
        </div>
      </div>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "orders", label: "Purchase Orders", count: pos.length },
          { id: "suppliers", label: "Branch Suppliers", count: suppliers.length },
        ]}
      />

      {tab === "orders" && (
        <Card>
          <CardHeader>
            <div className="flex w-full flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="relative flex-1 max-w-sm">
                <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
                <Input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search PO # or supplier..."
                  className="pl-9"
                />
              </div>
              <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-48">
                <option value="">All Order Statuses</option>
                <option value="DRAFT">Draft</option>
                <option value="APPROVED">Approved</option>
                <option value="PARTIALLY_RECEIVED">Partially Received</option>
                <option value="RECEIVED">Received</option>
              </Select>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            {poLoading ? (
              <div className="p-5">
                <Skeleton className="h-28" />
              </div>
            ) : filteredPos.length === 0 ? (
              <EmptyState title="No purchase orders" description="Create a draft purchase order for this branch." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">PO Number</th>
                      <th className="px-4 py-3">Supplier</th>
                      <th className="px-4 py-3">Order Date</th>
                      <th className="px-4 py-3">Expected Delivery</th>
                      <th className="px-4 py-3">Total Amount</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredPos.map((po) => {
                      const sup = supplierMap.get(po.supplier_id);
                      return (
                        <tr key={po.id} className="hover:bg-slate-50">
                          <td className="px-4 py-3 font-semibold text-[#172B45]">{po.po_number}</td>
                          <td className="px-4 py-3">{sup ? `${sup.supplier_code} — ${sup.name}` : po.supplier_id.slice(0, 8)}</td>
                          <td className="px-4 py-3 text-slate-500">{formatDate(po.order_date)}</td>
                          <td className="px-4 py-3 text-slate-500">{formatDate(po.expected_delivery_date)}</td>
                          <td className="px-4 py-3 font-semibold">{formatCurrency(po.total_amount)}</td>
                          <td className="px-4 py-3">
                            <Badge tone={po.status === "RECEIVED" ? "success" : po.status === "DRAFT" ? "neutral" : "info"}>
                              {po.status}
                            </Badge>
                          </td>
                          <td className="px-4 py-3 text-right">
                            <div className="inline-flex gap-1.5">
                              <Button size="sm" variant="ghost" onClick={() => setDetailPo(po)}>
                                <Eye className="h-3.5 w-3.5" />
                              </Button>
                              {po.status === "DRAFT" && (
                                <Button size="sm" variant="outline" disabled={!isOnline} onClick={() => approvePo.mutate(po.id)}>
                                  <CheckCircle2 className="h-3.5 w-3.5" />
                                  Approve
                                </Button>
                              )}
                              {(po.status === "APPROVED" || po.status === "PARTIALLY_RECEIVED") && (
                                <Button size="sm" disabled={!isOnline} onClick={() => openReceiveModal(po)}>
                                  <PackageCheck className="h-3.5 w-3.5" />
                                  Receive
                                </Button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {tab === "suppliers" && (
        <Card>
          <CardHeader>
            <CardTitle>Registered Branch Suppliers</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            {supLoading ? (
              <div className="p-5">
                <Skeleton className="h-24" />
              </div>
            ) : suppliers.length === 0 ? (
              <EmptyState title="No suppliers registered" description="Register suppliers specific to this branch." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Code</th>
                      <th className="px-4 py-3">Supplier Name</th>
                      <th className="px-4 py-3">Contact</th>
                      <th className="px-4 py-3">GSTIN</th>
                      <th className="px-4 py-3">Terms</th>
                      <th className="px-4 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {suppliers.map((s) => (
                      <tr key={s.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3 font-mono font-semibold text-[#172B45]">{s.supplier_code}</td>
                        <td className="px-4 py-3 font-medium">{s.name}</td>
                        <td className="px-4 py-3 text-slate-600">{[s.contact_person, s.phone].filter(Boolean).join(" · ") || "—"}</td>
                        <td className="px-4 py-3 font-mono text-slate-500">{s.gstin || "—"}</td>
                        <td className="px-4 py-3 text-slate-600">{s.payment_terms || "—"}</td>
                        <td className="px-4 py-3">
                          <Badge tone={s.is_active ? "success" : "neutral"}>{s.is_active ? "Active" : "Inactive"}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* PO Detail Modal */}
      <Modal open={!!detailPo} onClose={() => setDetailPo(null)} title={`PO Details — ${detailPo?.po_number ?? ""}`} size="lg">
        {detailPo && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-lg bg-[#F4F6F9] p-3.5 sm:grid-cols-4">
              <div>
                <p className="text-slate-500">Status</p>
                <p className="font-semibold text-[#172B45]">{detailPo.status}</p>
              </div>
              <div>
                <p className="text-slate-500">Subtotal</p>
                <p className="font-semibold">{formatCurrency(detailPo.subtotal)}</p>
              </div>
              <div>
                <p className="text-slate-500">Tax</p>
                <p className="font-semibold">{formatCurrency(detailPo.tax_amount)}</p>
              </div>
              <div>
                <p className="text-slate-500">Total</p>
                <p className="font-semibold text-[#087F5B]">{formatCurrency(detailPo.total_amount)}</p>
              </div>
            </div>
            <div className="overflow-x-auto rounded-lg border border-slate-200">
              <table className="w-full text-left">
                <thead className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Product</th>
                    <th className="px-3 py-2">Ordered</th>
                    <th className="px-3 py-2">Received</th>
                    <th className="px-3 py-2">Unit Cost</th>
                    <th className="px-3 py-2">Line Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {detailPo.items.map((it) => {
                    const p = productMap.get(it.branch_product_id);
                    return (
                      <tr key={it.id}>
                        <td className="px-3 py-2 font-medium">{p ? `${p.product_name} (${p.sku})` : it.branch_product_id}</td>
                        <td className="px-3 py-2">{formatNumber(it.ordered_quantity)}</td>
                        <td className="px-3 py-2">{formatNumber(it.received_quantity)}</td>
                        <td className="px-3 py-2">{formatCurrency(it.unit_purchase_price)}</td>
                        <td className="px-3 py-2 font-semibold">{formatCurrency(it.line_total)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>

      {/* Create Supplier Modal */}
      <Modal open={supModal} onClose={() => setSupModal(false)} title="Register Branch Supplier" size="md">
        <div className="space-y-3">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <FormField label="Supplier Code" required>
              <Input value={supCode} onChange={(e) => setSupCode(e.target.value)} placeholder="SUP-01" />
            </FormField>
            <FormField label="Supplier Legal Name" required>
              <Input value={supName} onChange={(e) => setSupName(e.target.value)} placeholder="Fresh Farms Ltd" />
            </FormField>
            <FormField label="Contact Person">
              <Input value={supContact} onChange={(e) => setSupContact(e.target.value)} />
            </FormField>
            <FormField label="Phone">
              <Input value={supPhone} onChange={(e) => setSupPhone(e.target.value)} />
            </FormField>
            <FormField label="GSTIN">
              <Input value={supGstin} onChange={(e) => setSupGstin(e.target.value)} />
            </FormField>
            <FormField label="Payment Terms">
              <Input value={supTerms} onChange={(e) => setSupTerms(e.target.value)} />
            </FormField>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setSupModal(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || !supCode.trim() || !supName.trim()} onClick={() => createSupplier.mutate()}>
              Save Supplier
            </Button>
          </div>
        </div>
      </Modal>

      {/* Create PO Modal */}
      <Modal open={poModal} onClose={() => setPoModal(false)} title="Create Draft Purchase Order" size="md">
        <div className="space-y-3">
          <FormField label="Supplier" required>
            <Select value={poSupplierId} onChange={(e) => setPoSupplierId(e.target.value)}>
              <option value="">Select supplier...</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.supplier_code} — {s.name}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Expected Delivery Date">
            <Input type="date" value={poExpectedDate} onChange={(e) => setPoExpectedDate(e.target.value)} />
          </FormField>
          <FormField label="Branch Product" required>
            <Select value={poProductId} onChange={(e) => setPoProductId(e.target.value)}>
              <option value="">Select product...</option>
              {(catalog?.items ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.sku} — {p.product_name}
                </option>
              ))}
            </Select>
          </FormField>
          <div className="grid grid-cols-3 gap-3">
            <FormField label="Quantity" required>
              <Input type="number" step="0.01" value={poQty} onChange={(e) => setPoQty(e.target.value)} />
            </FormField>
            <FormField label="Unit Cost" required>
              <Input type="number" step="0.01" value={poPrice} onChange={(e) => setPoPrice(e.target.value)} />
            </FormField>
            <FormField label="Tax %">
              <Input type="number" step="0.01" value={poTax} onChange={(e) => setPoTax(e.target.value)} />
            </FormField>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setPoModal(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || !poSupplierId || !poProductId} onClick={() => createPo.mutate()}>
              Create Draft PO
            </Button>
          </div>
        </div>
      </Modal>

      {/* Receive Goods Modal */}
      <Modal open={!!receivePo} onClose={() => setReceivePo(null)} title={`Receive Goods — ${receivePo?.po_number ?? ""}`} size="md">
        {receivePo && (
          <div className="space-y-3">
            <FormField label="Order Line Item" required>
              <Select value={recvItemId} onChange={(e) => setRecvItemId(e.target.value)}>
                {receivePo.items.map((it) => {
                  const p = productMap.get(it.branch_product_id);
                  return (
                    <option key={it.id} value={it.id}>
                      {p?.product_name ?? it.branch_product_id} (Remaining:{" "}
                      {Number(it.ordered_quantity) - Number(it.received_quantity)})
                    </option>
                  );
                })}
              </Select>
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Accepted Quantity" required>
                <Input type="number" step="0.01" value={recvQty} onChange={(e) => setRecvQty(e.target.value)} />
              </FormField>
              <FormField label="Rejected Quantity">
                <Input type="number" step="0.01" value={recvRejQty} onChange={(e) => setRecvRejQty(e.target.value)} />
              </FormField>
              <FormField label="Batch Number">
                <Input value={recvBatch} onChange={(e) => setRecvBatch(e.target.value)} placeholder="BATCH-2026-01" />
              </FormField>
              <FormField label="Expiry Date">
                <Input type="date" value={recvExpiry} onChange={(e) => setRecvExpiry(e.target.value)} />
              </FormField>
            </div>
            {Number(recvRejQty) > 0 && (
              <FormField label="Rejection Reason">
                <Input value={recvRejReason} onChange={(e) => setRecvRejReason(e.target.value)} placeholder="Damaged packaging" />
              </FormField>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setReceivePo(null)}>
                Cancel
              </Button>
              <Button disabled={!isOnline || receiveGoods.isPending} onClick={() => receiveGoods.mutate()}>
                Confirm Receipt
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Purchase Return Modal */}
      <Modal open={returnModal} onClose={() => setReturnModal(false)} title="Create Purchase Return to Supplier" size="sm">
        <div className="space-y-3">
          <FormField label="Supplier" required>
            <Select value={retSupplierId} onChange={(e) => setRetSupplierId(e.target.value)}>
              <option value="">Select supplier...</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Product" required>
            <Select value={retProdId} onChange={(e) => setRetProdId(e.target.value)}>
              <option value="">Select product...</option>
              {(catalog?.items ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.sku} — {p.product_name}
                </option>
              ))}
            </Select>
          </FormField>
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Return Quantity" required>
              <Input type="number" step="0.01" value={retQty} onChange={(e) => setRetQty(e.target.value)} />
            </FormField>
            <FormField label="Unit Cost" required>
              <Input type="number" step="0.01" value={retCost} onChange={(e) => setRetCost(e.target.value)} />
            </FormField>
          </div>
          <FormField label="Return Reason" required>
            <Input value={retReason} onChange={(e) => setRetReason(e.target.value)} placeholder="Expired/damaged batch return" />
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setReturnModal(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || !retSupplierId || !retProdId || retReason.length < 3} onClick={() => createReturn.mutate()}>
              Submit Return
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
