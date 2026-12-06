import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Laptop, ShieldAlert } from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { toast } from "@/stores/toastStore";
import type { UserSession } from "@/types/api";
import { Modal } from "@/components/ui/Modal";
import { Badge, Button, FormField, Input, Tabs } from "@/components/ui/primitives";
import { formatDateTime } from "@/utils/cn";

export function AccountSecurityModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState("password");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const { data: sessions = [], isLoading } = useQuery({
    queryKey: ["my-sessions"],
    queryFn: async () => (await apiClient.get<UserSession[]>("/auth/sessions")).data,
    enabled: open && tab === "sessions",
  });

  const changePwdMutation = useMutation({
    mutationFn: async () =>
      apiClient.post("/auth/password/change", {
        current_password: currentPassword,
        new_password: newPassword,
      }),
    onSuccess: () => {
      toast.success("Password updated", "Other active sessions have been revoked.");
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setFormError(null);
      onClose();
    },
    onError: (err) => setFormError(getApiErrorMessage(err)),
  });

  const revokeMutation = useMutation({
    mutationFn: async (sessionId: string) => apiClient.post(`/auth/sessions/${sessionId}/revoke`),
    onSuccess: () => {
      toast.success("Session revoked");
      queryClient.invalidateQueries({ queryKey: ["my-sessions"] });
    },
    onError: (err) => toast.error("Failed to revoke session", getApiErrorMessage(err)),
  });

  const handlePasswordSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (newPassword.length < 10) {
      setFormError("New password must be at least 10 characters.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setFormError("New password and confirmation do not match.");
      return;
    }
    changePwdMutation.mutate();
  };

  return (
    <Modal open={open} onClose={onClose} title="Account Security & Sessions" subtitle="Manage your password and active login sessions">
      <div className="space-y-4">
        <Tabs
          active={tab}
          onChange={setTab}
          tabs={[
            { id: "password", label: "Change Password" },
            { id: "sessions", label: "Active Sessions" },
          ]}
        />

        {tab === "password" ? (
          <form onSubmit={handlePasswordSubmit} className="space-y-3.5">
            {formError && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                {formError}
              </div>
            )}
            <FormField label="Current Password" required>
              <Input
                type="password"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                required
              />
            </FormField>
            <FormField label="New Password" required hint="Minimum 10 characters">
              <Input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
              />
            </FormField>
            <FormField label="Confirm New Password" required>
              <Input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
              />
            </FormField>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={onClose}>
                Cancel
              </Button>
              <Button type="submit" disabled={changePwdMutation.isPending}>
                <KeyRound className="h-4 w-4" />
                {changePwdMutation.isPending ? "Updating..." : "Update Password"}
              </Button>
            </div>
          </form>
        ) : (
          <div className="space-y-2.5">
            {isLoading ? (
              <p className="py-4 text-center text-xs text-slate-500">Loading sessions...</p>
            ) : sessions.length === 0 ? (
              <p className="py-4 text-center text-xs text-slate-500">No session history found.</p>
            ) : (
              sessions.map((s) => {
                const isRevoked = !!s.revoked_at;
                return (
                  <div key={s.id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 p-3 text-xs">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <Laptop className="h-3.5 w-3.5 text-slate-500" />
                        <span className="truncate font-medium text-[#172B45]">
                          {s.ip_address || "Unknown IP"}
                        </span>
                        <Badge tone={isRevoked ? "neutral" : "success"}>{isRevoked ? "Revoked" : "Active"}</Badge>
                      </div>
                      <p className="mt-1 truncate text-[11px] text-slate-500">
                        Started {formatDateTime(s.created_at)} · Expires {formatDateTime(s.expires_at)}
                      </p>
                    </div>
                    {!isRevoked && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={revokeMutation.isPending}
                        onClick={() => revokeMutation.mutate(s.id)}
                      >
                        <ShieldAlert className="h-3.5 w-3.5 text-rose-600" />
                        Revoke
                      </Button>
                    )}
                  </div>
                );
              })
            )}
          </div>
        )}
      </div>
    </Modal>
  );
}
