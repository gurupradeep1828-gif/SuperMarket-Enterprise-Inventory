import { useMemo, useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Check, PackageCheck, Plus, Send, X, XCircle } from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { toast } from "@/stores/toastStore";
import type { Branch, BranchProduct, PaginatedResponse, StockTransfer } from "@/types/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
  FormField,
  Input,
  Select,
  Skeleton,
} from "@/components/ui/primitives";
import { Modal } from "@/components/ui/Modal";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { formatDateTime, formatNumber } from "@/utils/cn";

interface OutletCtx {
  branchId: string;
  branches: Branch[];
  isOnline: boolean;
}

export function TransfersPage() {
  const { branchId, branches, isOnline } = useOutletContext<OutletCtx>();
  const queryClient = useQueryClient();

  const [statusFilter, setStatusFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [srcBranchId, setSrcBranchId] = useState("");
  const [srcProductId, setSrcProductId] = useState("");
  const [dstProductId, setDstProductId] = useState("");
  const [qty, setQty] = useState("1");
  const [notes, setNotes] = useState("");

  const [rejectTarget, setRejectTarget] = useState<StockTransfer | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [receiveTarget, setReceiveTarget] = useState<StockTransfer | null>(null);
  const [receivedQty, setReceivedQty] = useState("");
  const [discrepancyReason, setDiscrepancyReason] = useState("");
  const [cancelTarget, setCancelTarget] = useState<StockTransfer | null>(null);

  const { data: transfers = [], isLoading } = useQuery({
    queryKey: ["transfers"],
    queryFn: async () => (await apiClient.get<StockTransfer[]>("/transfers")).data,
  });

  const { data: dstCatalog } = useQuery({
    queryKey: ["branch-products", branchId],
    queryFn: async () =>
      (await apiClient.get<PaginatedResponse<BranchProduct>>(`/branches/${branchId}/products?page_size=200`)).data,
    enabled: !!branchId,
  });

  const branchNameMap = useMemo(() => new Map(branches.map((b) => [b.id, `${b.code} — ${b.name}`])), [branches]);

  const filteredTransfers = useMemo(
    () => transfers.filter((t) => (!statusFilter ? true : t.status === statusFilter)),
    [transfers, statusFilter]
  );

  const createTransfer = useMutation({
    mutationFn: async () =>
      apiClient.post("/transfers", {
        source_branch_id: srcBranchId,
        destination_branch_id: branchId,
        notes: notes || null,
        items: [
          {
            source_branch_product_id: srcProductId,
            destination_branch_product_id: dstProductId,
            requested_quantity: qty,
          },
        ],
      }),
    onSuccess: () => {
      toast.success("Transfer request submitted");
      queryClient.invalidateQueries({ queryKey: ["transfers"] });
      setCreateOpen(false);
      setNotes("");
    },
    onError: (err) => toast.error("Transfer request failed", getApiErrorMessage(err)),
  });

  const actionMutation = useMutation({
    mutationFn: async ({ id, action, body }: { id: string; action: string; body?: unknown }) =>
      apiClient.post(`/transfers/${id}/${action}`, body ?? {}),
    onSuccess: (_res, vars) => {
      toast.success(`Transfer ${vars.action} succeeded`);
      queryClient.invalidateQueries({ queryKey: ["transfers"] });
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      setRejectTarget(null);
      setRejectReason("");
      setReceiveTarget(null);
      setCancelTarget(null);
    },
    onError: (err) => toast.error("Transfer action failed", getApiErrorMessage(err)),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[#172B45]">Inter-Branch Stock Transfers</h2>
          <p className="text-xs text-slate-500">
            Equivalence-verified stock transfers with source reservation and destination confirmation.
          </p>
        </div>
        <Button disabled={!isOnline || !branchId} onClick={() => setCreateOpen(true)}>
          <Plus className="h-4 w-4" />
          Request Stock Transfer
        </Button>
      </div>

      <Card>
        <CardHeader>
          <div className="flex w-full flex-wrap items-center justify-between gap-3">
            <span className="text-xs font-medium text-slate-600">
              Showing <strong>{filteredTransfers.length}</strong> transfer record(s)
            </span>
            <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-48">
              <option value="">All Statuses</option>
              {["REQUESTED", "APPROVED", "IN_TRANSIT", "PARTIALLY_RECEIVED", "COMPLETED", "REJECTED", "CANCELLED"].map(
                (s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                )
              )}
            </Select>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="p-5">
              <Skeleton className="h-28" />
            </div>
          ) : filteredTransfers.length === 0 ? (
            <EmptyState title="No stock transfers" description="Request a transfer from another branch with mapped product equivalence." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Transfer Ref</th>
                    <th className="px-4 py-3">Route (Source → Dest)</th>
                    <th className="px-4 py-3">Quantities</th>
                    <th className="px-4 py-3">Created</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3 text-right">Workflow Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredTransfers.map((tr) => (
                    <tr key={tr.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-semibold text-[#172B45]">{tr.transfer_number}</td>
                      <td className="px-4 py-3">
                        <div className="inline-flex items-center gap-1.5 font-medium text-[#172B45]">
                          <span>{branchNameMap.get(tr.source_branch_id) ?? tr.source_branch_id.slice(0, 8)}</span>
                          <ArrowRight className="h-3 w-3 text-slate-400" />
                          <span>{branchNameMap.get(tr.destination_branch_id) ?? tr.destination_branch_id.slice(0, 8)}</span>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-slate-600">
                        {tr.items.map((it) => (
                          <div key={it.id}>
                            Req {formatNumber(it.requested_quantity)} · Disp {formatNumber(it.dispatched_quantity)} · Recv{" "}
                            {formatNumber(it.received_quantity)}
                          </div>
                        ))}
                      </td>
                      <td className="px-4 py-3 text-slate-500">{formatDateTime(tr.created_at)}</td>
                      <td className="px-4 py-3">
                        <Badge
                          tone={
                            tr.status === "COMPLETED"
                              ? "success"
                              : tr.status === "REJECTED" || tr.status === "CANCELLED"
                                ? "danger"
                                : "info"
                          }
                        >
                          {tr.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex flex-wrap justify-end gap-1.5">
                          {tr.status === "REQUESTED" && tr.source_branch_id === branchId && (
                            <>
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={!isOnline}
                                onClick={() => actionMutation.mutate({ id: tr.id, action: "approve" })}
                              >
                                <Check className="h-3.5 w-3.5" />
                                Approve
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                disabled={!isOnline}
                                onClick={() => setRejectTarget(tr)}
                              >
                                <X className="h-3.5 w-3.5 text-rose-600" />
                                Reject
                              </Button>
                            </>
                          )}
                          {tr.status === "APPROVED" && tr.source_branch_id === branchId && (
                            <Button
                              size="sm"
                              disabled={!isOnline}
                              onClick={() => actionMutation.mutate({ id: tr.id, action: "dispatch" })}
                            >
                              <Send className="h-3.5 w-3.5" />
                              Dispatch
                            </Button>
                          )}
                          {(tr.status === "DISPATCHED" || tr.status === "IN_TRANSIT") &&
                            tr.destination_branch_id === branchId && (
                              <Button
                                size="sm"
                                disabled={!isOnline}
                                onClick={() => {
                                  setReceiveTarget(tr);
                                  setReceivedQty(tr.items[0]?.dispatched_quantity ?? "0");
                                  setDiscrepancyReason("");
                                }}
                              >
                                <PackageCheck className="h-3.5 w-3.5" />
                                Receive
                              </Button>
                            )}
                          {(tr.status === "REQUESTED" || tr.status === "APPROVED") && (
                            <Button size="sm" variant="ghost" disabled={!isOnline} onClick={() => setCancelTarget(tr)}>
                              <XCircle className="h-3.5 w-3.5 text-rose-600" />
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Request Transfer Modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Request Incoming Stock Transfer" size="md">
        <div className="space-y-3">
          <FormField label="Source Branch" required>
            <Select value={srcBranchId} onChange={(e) => setSrcBranchId(e.target.value)}>
              <option value="">Select source branch...</option>
              {branches
                .filter((b) => b.id !== branchId)
                .map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.code} — {b.name}
                  </option>
                ))}
            </Select>
          </FormField>
          <FormField label="Source Branch Product ID" required hint="Must have an active equivalence mapping">
            <Input value={srcProductId} onChange={(e) => setSrcProductId(e.target.value)} placeholder="Source product UUID" />
          </FormField>
          <FormField label="Destination Product (Active Branch)" required>
            <Select value={dstProductId} onChange={(e) => setDstProductId(e.target.value)}>
              <option value="">Select destination product...</option>
              {(dstCatalog?.items ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.sku} — {p.product_name}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Requested Quantity (Source Unit)" required>
            <Input type="number" step="0.01" value={qty} onChange={(e) => setQty(e.target.value)} />
          </FormField>
          <FormField label="Notes">
            <Input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Optional transfer notes" />
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || !srcBranchId || !srcProductId || !dstProductId} onClick={() => createTransfer.mutate()}>
              Submit Request
            </Button>
          </div>
        </div>
      </Modal>

      {/* Reject Modal */}
      <Modal open={!!rejectTarget} onClose={() => setRejectTarget(null)} title={`Reject ${rejectTarget?.transfer_number ?? ""}`} size="sm">
        <div className="space-y-3">
          <FormField label="Rejection Reason" required>
            <Input value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} placeholder="Insufficient stock or schedule conflict" />
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setRejectTarget(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={!isOnline || rejectReason.length < 3}
              onClick={() => rejectTarget && actionMutation.mutate({ id: rejectTarget.id, action: "reject", body: { reason: rejectReason } })}
            >
              Reject Transfer
            </Button>
          </div>
        </div>
      </Modal>

      {/* Receive Modal */}
      <Modal open={!!receiveTarget} onClose={() => setReceiveTarget(null)} title={`Confirm Receipt — ${receiveTarget?.transfer_number ?? ""}`} size="sm">
        {receiveTarget && (
          <div className="space-y-3">
            <FormField label="Received Quantity (Source Unit)" required>
              <Input type="number" step="0.01" value={receivedQty} onChange={(e) => setReceivedQty(e.target.value)} />
            </FormField>
            <FormField label="Discrepancy Reason (If partial)">
              <Input value={discrepancyReason} onChange={(e) => setDiscrepancyReason(e.target.value)} placeholder="Transit shortage/damage" />
            </FormField>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setReceiveTarget(null)}>
                Cancel
              </Button>
              <Button
                disabled={!isOnline}
                onClick={() =>
                  actionMutation.mutate({
                    id: receiveTarget.id,
                    action: "receive",
                    body: {
                      items: [
                        {
                          transfer_item_id: receiveTarget.items[0].id,
                          received_quantity: receivedQty,
                          discrepancy_reason: discrepancyReason || null,
                        },
                      ],
                    },
                  })
                }
              >
                Confirm Stock Receipt
              </Button>
            </div>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={!!cancelTarget}
        onClose={() => setCancelTarget(null)}
        onConfirm={() => cancelTarget && actionMutation.mutate({ id: cancelTarget.id, action: "cancel" })}
        title="Cancel Stock Transfer"
        description={`Cancel ${cancelTarget?.transfer_number}? Any reserved stock at the source branch will be released immediately.`}
        confirmLabel="Cancel Transfer"
        loading={actionMutation.isPending}
      />
    </div>
  );
}
