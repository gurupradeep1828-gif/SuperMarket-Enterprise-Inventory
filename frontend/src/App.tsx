import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuthStore } from "@/stores/authStore";
import { AppLayout } from "@/layouts/AppLayout";
import { ToastContainer } from "@/components/ui/ToastContainer";
import { LoginPage } from "@/pages/LoginPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { InventoryPage } from "@/pages/InventoryPage";
import { BranchesPage } from "@/pages/BranchesPage";
import { PurchasingPage } from "@/pages/PurchasingPage";
import { TransfersPage } from "@/pages/TransfersPage";
import { BillingIntegrationPage } from "@/pages/BillingIntegrationPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { AdminPage } from "@/pages/AdminPage";

function ProtectedRoute({ children }: { children: ReactNode }) {
  const token = useAuthStore((s) => s.accessToken);
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return <>{children}</>;
}

function SuperAdminRoute({ children }: { children: ReactNode }) {
  const user = useAuthStore((s) => s.user);
  if (user?.role !== "SUPER_ADMIN") {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

export function App() {
  return (
    <>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <AppLayout />
            </ProtectedRoute>
          }
        >
          <Route index element={<DashboardPage />} />
          <Route path="inventory" element={<InventoryPage />} />
          <Route path="catalog" element={<InventoryPage defaultTab="stock" />} />
          <Route path="batches" element={<InventoryPage defaultTab="batches" />} />
          <Route path="branches" element={<BranchesPage />} />
          <Route path="purchasing" element={<PurchasingPage />} />
          <Route path="transfers" element={<TransfersPage />} />
          <Route path="billing" element={<BillingIntegrationPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route
            path="admin"
            element={
              <SuperAdminRoute>
                <AdminPage />
              </SuperAdminRoute>
            }
          />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <ToastContainer />
    </>
  );
}

export default App;
