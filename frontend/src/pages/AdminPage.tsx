import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Plus, UserCheck, UserX } from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { toast } from "@/stores/toastStore";
import type { AuditLogEntry, Branch, PaginatedResponse, UserAccount } from "@/types/api";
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
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { formatDateTime } from "@/utils/cn";

export function AdminPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState("users");
  const [userModal, setUserModal] = useState(false);
  const [toggleTarget, setToggleTarget] = useState<UserAccount | null>(null);
  const [resetTokenOut, setResetTokenOut] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [roleName, setRoleName] = useState<"BRANCH_MANAGER" | "SUPER_ADMIN">("BRANCH_MANAGER");
  const [assignedBranchId, setAssignedBranchId] = useState("");

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: async () => (await apiClient.get<Branch[]>("/branches")).data,
  });

  const { data: users = [], isLoading: usersLoading } = useQuery({
    queryKey: ["admin-users"],
    queryFn: async () => (await apiClient.get<UserAccount[]>("/users")).data,
  });

  const { data: auditLogs } = useQuery({
    queryKey: ["audit-logs"],
    queryFn: async () => (await apiClient.get<PaginatedResponse<AuditLogEntry>>("/audit-logs?page_size=40")).data,
    enabled: tab === "audit",
  });

  const branchCodeMap = useMemo(() => new Map(branches.map((b) => [b.id, `${b.code} — ${b.name}`])), [branches]);

  const createUser = useMutation({
    mutationFn: async () =>
      apiClient.post("/users", {
        email,
        full_name: fullName,
        password,
        role_name: roleName,
        branch_ids: roleName === "BRANCH_MANAGER" && assignedBranchId ? [assignedBranchId] : [],
      }),
    onSuccess: () => {
      toast.success("User created");
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setUserModal(false);
      setEmail("");
      setFullName("");
      setPassword("");
    },
    onError: (err) => toast.error("Failed to create user", getApiErrorMessage(err)),
  });

  const toggleUserActive = useMutation({
    mutationFn: async (u: UserAccount) => apiClient.put(`/users/${u.id}`, { is_active: !u.is_active }),
    onSuccess: (_res, u) => {
      toast.success(u.is_active ? "User deactivated" : "User activated");
      queryClient.invalidateQueries({ queryKey: ["admin-users"] });
      setToggleTarget(null);
    },
    onError: (err) => toast.error("Update failed", getApiErrorMessage(err)),
  });

  const issueResetToken = useMutation({
    mutationFn: async (userId: string) => apiClient.post<{ reset_token: string }>(`/users/${userId}/reset-token`),
    onSuccess: (res) => {
      setResetTokenOut(res.data.reset_token);
      toast.success("Password reset token generated");
    },
    onError: (err) => toast.error("Failed to generate reset token", getApiErrorMessage(err)),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[#172B45]">User Management & Governance</h2>
          <p className="text-xs text-slate-500">Manage Super Admins, Branch Managers, branch assignments, and security logs.</p>
        </div>
        <Button onClick={() => setUserModal(true)}>
          <Plus className="h-4 w-4" />
          Create User
        </Button>
      </div>

      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "users", label: "System Users", count: users.length },
          { id: "audit", label: "Security & Audit Trail" },
        ]}
      />

      {tab === "users" && (
        <Card>
          <CardHeader>
            <CardTitle>Registered Accounts</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            {usersLoading ? (
              <div className="p-5">
                <Skeleton className="h-28" />
              </div>
            ) : users.length === 0 ? (
              <EmptyState title="No users found" />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">User Name</th>
                      <th className="px-4 py-3">Email</th>
                      <th className="px-4 py-3">Role</th>
                      <th className="px-4 py-3">Assigned Branch</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {users.map((u) => (
                      <tr key={u.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3 font-semibold text-[#172B45]">{u.full_name}</td>
                        <td className="px-4 py-3 text-slate-600">{u.email}</td>
                        <td className="px-4 py-3">
                          <Badge tone={u.role_name === "SUPER_ADMIN" ? "info" : "neutral"}>{u.role_name}</Badge>
                        </td>
                        <td className="px-4 py-3 text-slate-600">
                          {u.role_name === "SUPER_ADMIN"
                            ? "All 4 Branches"
                            : u.branch_ids.map((id) => branchCodeMap.get(id) ?? id.slice(0, 8)).join(", ") || "Unassigned"}
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={u.is_active ? "success" : "danger"}>{u.is_active ? "Active" : "Disabled"}</Badge>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="inline-flex gap-1.5">
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => issueResetToken.mutate(u.id)}
                              title="Issue Password Reset Token"
                            >
                              <KeyRound className="h-3.5 w-3.5" />
                              Reset
                            </Button>
                            <Button size="sm" variant="outline" onClick={() => setToggleTarget(u)}>
                              {u.is_active ? <UserX className="h-3.5 w-3.5 text-rose-600" /> : <UserCheck className="h-3.5 w-3.5 text-[#087F5B]" />}
                            </Button>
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
      )}

      {tab === "audit" && (
        <Card>
          <CardHeader>
            <CardTitle>Immutable Audit Logs</CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Timestamp</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Entity</th>
                    <th className="px-4 py-3">IP Address</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(auditLogs?.items ?? []).map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 text-slate-500">{formatDateTime(log.created_at)}</td>
                      <td className="px-4 py-2.5 font-semibold text-[#172B45]">{log.action}</td>
                      <td className="px-4 py-2.5 text-slate-600">
                        {log.entity_type} {log.entity_id ? `(${log.entity_id.slice(0, 8)})` : ""}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-slate-500">{log.ip_address || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Create User Modal */}
      <Modal open={userModal} onClose={() => setUserModal(false)} title="Create System User" size="sm">
        <div className="space-y-3">
          <FormField label="Full Name" required>
            <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Branch Manager Name" />
          </FormField>
          <FormField label="Work Email" required>
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="manager@freshmart.com" />
          </FormField>
          <FormField label="Password" required hint="Minimum 10 characters">
            <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </FormField>
          <FormField label="Role" required>
            <Select value={roleName} onChange={(e) => setRoleName(e.target.value as "BRANCH_MANAGER" | "SUPER_ADMIN")}>
              <option value="BRANCH_MANAGER">Branch Manager</option>
              <option value="SUPER_ADMIN">Super Admin</option>
            </Select>
          </FormField>
          {roleName === "BRANCH_MANAGER" && (
            <FormField label="Assigned Branch" required>
              <Select value={assignedBranchId} onChange={(e) => setAssignedBranchId(e.target.value)}>
                <option value="">Select branch...</option>
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.code} — {b.name}
                  </option>
                ))}
              </Select>
            </FormField>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setUserModal(false)}>
              Cancel
            </Button>
            <Button
              disabled={
                !fullName.trim() ||
                !email.trim() ||
                password.length < 10 ||
                (roleName === "BRANCH_MANAGER" && !assignedBranchId)
              }
              onClick={() => createUser.mutate()}
            >
              Create User
            </Button>
          </div>
        </div>
      </Modal>

      <Modal open={!!resetTokenOut} onClose={() => setResetTokenOut(null)} title="One-Time Password Reset Token" size="sm">
        <div className="space-y-3 text-xs">
          <p className="text-slate-600">
            Provide this short-lived token securely to the user for <code>/api/v1/auth/password-reset/confirm</code>:
          </p>
          <div className="break-all rounded-lg bg-[#F4F6F9] p-3 font-mono text-[11px] text-[#172B45]">
            {resetTokenOut}
          </div>
          <div className="flex justify-end">
            <Button onClick={() => setResetTokenOut(null)}>Done</Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={!!toggleTarget}
        onClose={() => setToggleTarget(null)}
        onConfirm={() => toggleTarget && toggleUserActive.mutate(toggleTarget)}
        title={toggleTarget?.is_active ? "Deactivate User Account" : "Activate User Account"}
        description={
          toggleTarget?.is_active
            ? `Deactivating ${toggleTarget.full_name} will immediately revoke all active login sessions.`
            : `Re-activate ${toggleTarget?.full_name}'s account?`
        }
        confirmLabel={toggleTarget?.is_active ? "Deactivate" : "Activate"}
        variant={toggleTarget?.is_active ? "danger" : "primary"}
        loading={toggleUserActive.isPending}
      />
    </div>
  );
}
