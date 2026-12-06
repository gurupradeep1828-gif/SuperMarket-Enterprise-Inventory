import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Edit3, Eye, MapPin, Plus } from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import { toast } from "@/stores/toastStore";
import type { Branch, BranchSummary, StockAgeingBucket } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorState,
  FormField,
  Input,
  Skeleton,
} from "@/components/ui/primitives";
import { Modal } from "@/components/ui/Modal";
import { formatCurrency, formatNumber } from "@/utils/cn";

export function BranchesPage() {
  const queryClient = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const setActiveBranchId = useAuthStore((s) => s.setActiveBranchId);
  const isSuperAdmin = user?.role === "SUPER_ADMIN";

  const [detailBranch, setDetailBranch] = useState<Branch | null>(null);
  const [branchModalOpen, setBranchModalOpen] = useState(false);
  const [editingBranch, setEditingBranch] = useState<Branch | null>(null);

  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [city, setCity] = useState("");
  const [stateName, setStateName] = useState("");
  const [gstin, setGstin] = useState("");
  const [allowNeg, setAllowNeg] = useState(false);

  const {
    data: branches = [],
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["branches"],
    queryFn: async () => (await apiClient.get<Branch[]>("/branches")).data,
  });

  const { data: summaries = [] } = useQuery({
    queryKey: ["branch-summaries"],
    queryFn: async () => (await apiClient.get<BranchSummary[]>("/reports/branch-summary")).data,
  });

  const { data: ageing = [] } = useQuery({
    queryKey: ["branch-ageing-detail", detailBranch?.id],
    queryFn: async () => (await apiClient.get<StockAgeingBucket[]>(`/branches/${detailBranch!.id}/inventory/ageing`)).data,
    enabled: !!detailBranch,
  });

  const saveBranchMutation = useMutation({
    mutationFn: async () => {
      if (editingBranch) {
        return apiClient.put(`/branches/${editingBranch.id}`, {
          name,
          city: city || null,
          state: stateName || null,
          gstin: gstin || null,
          allow_negative_stock: allowNeg,
        });
      }
      return apiClient.post("/branches", {
        code,
        name,
        city: city || null,
        state: stateName || null,
        gstin: gstin || null,
        allow_negative_stock: allowNeg,
      });
    },
    onSuccess: () => {
      toast.success(editingBranch ? "Branch updated" : "Branch created");
      queryClient.invalidateQueries({ queryKey: ["branches"] });
      queryClient.invalidateQueries({ queryKey: ["branch-summaries"] });
      setBranchModalOpen(false);
    },
    onError: (err) => toast.error("Failed to save branch", getApiErrorMessage(err)),
  });

  const summaryMap = new Map(summaries.map((s) => [s.branch_id, s]));

  const openCreate = () => {
    setEditingBranch(null);
    setCode("");
    setName("");
    setCity("");
    setStateName("");
    setGstin("");
    setAllowNeg(false);
    setBranchModalOpen(true);
  };

  const openEdit = (b: Branch) => {
    setEditingBranch(b);
    setCode(b.code);
    setName(b.name);
    setCity(b.city ?? "");
    setStateName(b.state ?? "");
    setGstin(b.gstin ?? "");
    setAllowNeg(b.allow_negative_stock);
    setBranchModalOpen(true);
  };

  if (isError) return <ErrorState message={getApiErrorMessage(error)} onRetry={() => refetch()} />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[#172B45]">Supermarket Branches ({branches.length})</h2>
          <p className="text-xs text-slate-500">
            Independent branch operations, stock valuation, and billing health per location.
          </p>
        </div>
        {isSuperAdmin && (
          <Button onClick={openCreate}>
            <Plus className="h-4 w-4" />
            Add Branch
          </Button>
        )}
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-48" />
          ))}
        </div>
      ) : branches.length === 0 ? (
        <EmptyState title="No branches accessible" description="Contact your Super Admin to verify branch assignments." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {branches.map((b) => {
            const sum = summaryMap.get(b.id);
            return (
              <Card key={b.id} className="transition-shadow hover:shadow-md">
                <CardHeader>
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#101C32] text-white">
                      <Building2 className="h-4 w-4" />
                    </div>
                    <div>
                      <CardTitle>
                        {b.code} — {b.name}
                      </CardTitle>
                      <p className="flex items-center gap-1 text-xs text-slate-500">
                        <MapPin className="h-3 w-3" />
                        {[b.city, b.state].filter(Boolean).join(", ") || "Location not set"}
                      </p>
                    </div>
                  </div>
                  <Badge tone={b.is_active ? "success" : "danger"}>{b.is_active ? "Active" : "Inactive"}</Badge>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                    <div className="rounded-lg bg-[#F4F6F9] p-2.5">
                      <p className="text-slate-500">Stock Value</p>
                      <p className="mt-0.5 font-semibold text-[#172B45]">
                        {sum ? formatCurrency(sum.stock_cost_value, b.currency_code) : "—"}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#F4F6F9] p-2.5">
                      <p className="text-slate-500">Active SKUs</p>
                      <p className="mt-0.5 font-semibold text-[#172B45]">{sum?.active_products ?? "—"}</p>
                    </div>
                    <div className="rounded-lg bg-[#F4F6F9] p-2.5">
                      <p className="text-slate-500">30d Sales</p>
                      <p className="mt-0.5 font-semibold text-[#087F5B]">
                        {sum ? formatCurrency(sum.sales_revenue_30d, b.currency_code) : "—"}
                      </p>
                    </div>
                    <div className="rounded-lg bg-[#F4F6F9] p-2.5">
                      <p className="text-slate-500">Low / Out</p>
                      <p className="mt-0.5 font-semibold text-amber-700">
                        {sum ? `${sum.low_stock_count} / ${sum.out_of_stock_count}` : "—"}
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs">
                    <span className="text-slate-500">
                      GSTIN: {b.gstin || "Unset"} · Billing:{" "}
                      <strong>{sum?.integration_status ?? "NOT_CONFIGURED"}</strong>
                    </span>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setActiveBranchId(b.id);
                          setDetailBranch(b);
                        }}
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Details
                      </Button>
                      {isSuperAdmin && (
                        <Button size="sm" variant="ghost" onClick={() => openEdit(b)}>
                          <Edit3 className="h-3.5 w-3.5" />
                          Edit
                        </Button>
                      )}
                    </div>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* Branch Detail Modal */}
      <Modal
        open={!!detailBranch}
        onClose={() => setDetailBranch(null)}
        title={detailBranch ? `${detailBranch.code} — ${detailBranch.name}` : ""}
        subtitle="Branch metadata and live inventory ageing breakdown"
        size="lg"
      >
        {detailBranch && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 rounded-lg bg-[#F4F6F9] p-3.5 sm:grid-cols-3">
              <div>
                <p className="text-slate-500">Timezone / Currency</p>
                <p className="font-semibold text-[#172B45]">
                  {detailBranch.timezone} · {detailBranch.currency_code}
                </p>
              </div>
              <div>
                <p className="text-slate-500">Negative Stock Policy</p>
                <p className="font-semibold text-[#172B45]">
                  {detailBranch.allow_negative_stock ? "Allowed" : "Strictly Blocked"}
                </p>
              </div>
              <div>
                <p className="text-slate-500">GSTIN</p>
                <p className="font-semibold text-[#172B45]">{detailBranch.gstin || "Not configured"}</p>
              </div>
            </div>

            <div>
              <h4 className="mb-2 font-semibold uppercase tracking-wider text-slate-500">
                Stock Ageing Breakdown ({ageing.length} stocked SKUs)
              </h4>
              {ageing.length === 0 ? (
                <p className="text-slate-500">No positive stock units in this branch yet.</p>
              ) : (
                <div className="max-h-64 overflow-y-auto rounded-lg border border-slate-200">
                  <table className="w-full text-left">
                    <thead className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase text-slate-500">
                      <tr>
                        <th className="px-3 py-2">SKU</th>
                        <th className="px-3 py-2">Product</th>
                        <th className="px-3 py-2">Qty</th>
                        <th className="px-3 py-2">Age Bucket</th>
                        <th className="px-3 py-2">Cost Value</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {ageing.map((a) => (
                        <tr key={a.branch_product_id}>
                          <td className="px-3 py-2 font-mono">{a.sku}</td>
                          <td className="px-3 py-2 font-medium text-[#172B45]">{a.product_name}</td>
                          <td className="px-3 py-2">{formatNumber(a.available_quantity)}</td>
                          <td className="px-3 py-2">
                            <Badge tone={a.ageing_bucket === "90+_DAYS" ? "warning" : "neutral"}>{a.ageing_bucket}</Badge>
                          </td>
                          <td className="px-3 py-2 font-medium">{formatCurrency(a.cost_value)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* Create/Edit Branch Modal */}
      <Modal
        open={branchModalOpen}
        onClose={() => setBranchModalOpen(false)}
        title={editingBranch ? `Edit Branch — ${editingBranch.code}` : "Create New Branch"}
        size="sm"
      >
        <div className="space-y-3">
          {!editingBranch && (
            <FormField label="Branch Code" required>
              <Input value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} placeholder="BR05" />
            </FormField>
          )}
          <FormField label="Branch Name" required>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Southpoint Superstore" />
          </FormField>
          <div className="grid grid-cols-2 gap-3">
            <FormField label="City">
              <Input value={city} onChange={(e) => setCity(e.target.value)} />
            </FormField>
            <FormField label="State">
              <Input value={stateName} onChange={(e) => setStateName(e.target.value)} />
            </FormField>
          </div>
          <FormField label="GSTIN">
            <Input value={gstin} onChange={(e) => setGstin(e.target.value)} />
          </FormField>
          <label className="flex items-center gap-2 text-xs text-[#172B45]">
            <input type="checkbox" checked={allowNeg} onChange={(e) => setAllowNeg(e.target.checked)} />
            Allow negative stock (not recommended)
          </label>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setBranchModalOpen(false)}>
              Cancel
            </Button>
            <Button disabled={!name.trim() || (!editingBranch && !code.trim())} onClick={() => saveBranchMutation.mutate()}>
              {editingBranch ? "Save Branch" : "Create Branch"}
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
