import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { AuthenticatedUser } from "@/types/api";

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: AuthenticatedUser | null;
  activeBranchId: string | null;
  setSession: (payload: { accessToken: string; refreshToken: string; user: AuthenticatedUser }) => void;
  setActiveBranchId: (branchId: string) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      activeBranchId: null,
      setSession: ({ accessToken, refreshToken, user }) => {
        const current = get().activeBranchId;
        const validCurrent =
          current && (user.role === "SUPER_ADMIN" || user.branch_ids.includes(current))
            ? current
            : user.branch_ids[0] ?? null;
        set({ accessToken, refreshToken, user, activeBranchId: validCurrent });
      },
      setActiveBranchId: (branchId) => {
        const user = get().user;
        if (!user) return;
        if (user.role === "SUPER_ADMIN" || user.branch_ids.includes(branchId)) {
          set({ activeBranchId: branchId });
        }
      },
      clearSession: () => set({ accessToken: null, refreshToken: null, user: null, activeBranchId: null }),
    }),
    {
      name: "freshmart-auth-session",
    }
  )
);
