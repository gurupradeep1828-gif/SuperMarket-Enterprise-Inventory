import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "@/App";
import { useAuthStore } from "@/stores/authStore";
import { apiClient } from "@/services/api";

function renderApp(initialPath = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialPath]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("FreshMart ERP Enterprise UI", () => {
  it("redirects unauthenticated user to enterprise login page", () => {
    useAuthStore.getState().clearSession();
    renderApp("/");
    expect(screen.getByText(/Sign in to your account/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Sign In Securely/i })).toBeInTheDocument();
  });

  it("enforces role-aware navigation and offline read-only mutation guard for branch manager", async () => {
    useAuthStore.getState().setSession({
      accessToken: "fake-token",
      refreshToken: "fake-refresh",
      user: {
        id: "u1",
        email: "mgr1@freshmart.com",
        full_name: "Branch 1 Mgr",
        role: "BRANCH_MANAGER",
        permissions: ["branch:read", "product:write"],
        branch_ids: ["b1"],
        must_reset_password: false,
      },
    });

    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/branches") {
        return {
          data: [
            {
              id: "b1",
              code: "BR01",
              name: "Downtown Central",
              city: "Mumbai",
              currency_code: "INR",
              timezone: "Asia/Kolkata",
              allow_negative_stock: false,
              is_active: true,
            },
          ],
        } as never;
      }
      if (url.includes("/products")) {
        return { data: { items: [], total: 0, page: 1, page_size: 200 } } as never;
      }
      return { data: [] } as never;
    });

    renderApp("/inventory");
    expect(await screen.findByText(/Inventory & Catalog — BR01/i)).toBeInTheDocument();
    expect(screen.queryByText(/User Management/i)).not.toBeInTheDocument();

    const addBtn = screen.getByRole("button", { name: /Add Branch Product/i });
    expect(addBtn).not.toBeDisabled();

    fireEvent(window, new Event("offline"));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Offline Read-Only Mode/i);
    expect(addBtn).toBeDisabled();
  });

  it("shows User Management navigation for Super Admin", async () => {
    useAuthStore.getState().setSession({
      accessToken: "admin-token",
      refreshToken: "admin-refresh",
      user: {
        id: "admin-1",
        email: "admin@freshmart.com",
        full_name: "Enterprise Super Admin",
        role: "SUPER_ADMIN",
        permissions: ["user:write"],
        branch_ids: [],
        must_reset_password: false,
      },
    });

    vi.spyOn(apiClient, "get").mockImplementation(async (url: string) => {
      if (url === "/branches") {
        return {
          data: [
            {
              id: "b1",
              code: "BR01",
              name: "Downtown Central",
              currency_code: "INR",
              timezone: "Asia/Kolkata",
              allow_negative_stock: false,
              is_active: true,
            },
          ],
        } as never;
      }
      if (url === "/users") {
        return { data: [] } as never;
      }
      return { data: [] } as never;
    });

    renderApp("/admin");
    expect(await screen.findByText(/User Management & Governance/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "User Management" })).toBeInTheDocument();
  });
});
