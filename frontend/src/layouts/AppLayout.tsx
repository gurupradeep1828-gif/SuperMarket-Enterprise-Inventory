import { useEffect, useMemo, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeftRight,
  BarChart3,
  Bell,
  Building2,
  ChevronDown,
  ChevronRight,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Receipt,
  Search,
  ShoppingBag,
  Store,
  Users,
  WifiOff,
  X,
} from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import { toast } from "@/stores/toastStore";
import { useOnlineStatus } from "@/hooks/useOnlineStatus";
import type { AppNotification, Branch } from "@/types/api";
import { Badge, Input, Select } from "@/components/ui/primitives";
import { AccountSecurityModal } from "@/components/AccountSecurityModal";
import { cn, formatDateTime } from "@/utils/cn";

const ROUTE_TITLES: Record<string, string> = {
  "/": "Executive Dashboard",
  "/inventory": "Inventory & Catalog",
  "/catalog": "Inventory & Catalog",
  "/batches": "Inventory & Catalog",
  "/branches": "Branch Operations",
  "/purchasing": "Suppliers & Purchases",
  "/transfers": "Stock Transfers",
  "/billing": "Sales & Billing Sync",
  "/reports": "Reports & Analytics",
  "/admin": "User Management",
};

export function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [securityModalOpen, setSecurityModalOpen] = useState(false);
  const [globalSearch, setGlobalSearch] = useState("");

  const isOnline = useOnlineStatus();
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();

  const { user, activeBranchId, setActiveBranchId, refreshToken, clearSession } = useAuthStore();

  const { data: branches = [] } = useQuery({
    queryKey: ["branches"],
    queryFn: async () => (await apiClient.get<Branch[]>("/branches")).data,
    enabled: !!user,
  });

  const currentBranchId = activeBranchId ?? branches[0]?.id ?? "";
  if (!activeBranchId && branches[0]?.id) {
    setActiveBranchId(branches[0].id);
  }

  const { data: notifications = [] } = useQuery({
    queryKey: ["notifications"],
    queryFn: async () => (await apiClient.get<AppNotification[]>("/notifications?unread_only=true")).data,
    enabled: !!user && isOnline,
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
    refetchOnWindowFocus: true,
  });

  const seenNotifIdsRef = useRef<Set<string> | null>(null);
  useEffect(() => {
    if (seenNotifIdsRef.current === null) {
      seenNotifIdsRef.current = new Set(notifications.map((n) => n.id));
      return;
    }
    for (const n of notifications) {
      if (!seenNotifIdsRef.current.has(n.id)) {
        seenNotifIdsRef.current.add(n.id);
        if (n.severity === "CRITICAL") toast.error(n.title, n.message);
        else toast.warning(n.title, n.message);
      }
    }
  }, [notifications]);

  const markReadMutation = useMutation({
    mutationFn: async (id: string) => apiClient.post(`/notifications/${id}/read`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      toast.success("Alert acknowledged");
    },
    onError: (err) => toast.error("Failed to mark alert read", getApiErrorMessage(err)),
  });

  const markAllReadMutation = useMutation({
    mutationFn: async () => apiClient.post("/notifications/read-all"),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
      toast.success("All alerts acknowledged");
    },
    onError: (err) => toast.error("Failed to clear alerts", getApiErrorMessage(err)),
  });

  const handleLogout = async () => {
    try {
      await apiClient.post("/auth/logout", { refresh_token: refreshToken });
    } catch {
      // Clear local session even if server logout fails
    } finally {
      clearSession();
      navigate("/login");
    }
  };

  const handleQuickSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = globalSearch.trim();
    navigate(q ? `/inventory?search=${encodeURIComponent(q)}` : "/inventory");
    setMobileOpen(false);
  };

  const navItems = useMemo(
    () => [
      { to: "/", label: "Dashboard", icon: LayoutDashboard, matchPaths: ["/"] },
      {
        to: "/inventory",
        label: "Inventory",
        icon: Package,
        matchPaths: ["/inventory", "/catalog", "/batches"],
      },
      { to: "/branches", label: "Branches", icon: Building2, matchPaths: ["/branches"] },
      { to: "/purchasing", label: "Purchases", icon: ShoppingBag, matchPaths: ["/purchasing"] },
      { to: "/transfers", label: "Stock Transfers", icon: ArrowLeftRight, matchPaths: ["/transfers"] },
      { to: "/billing", label: "Sales & Billing", icon: Receipt, matchPaths: ["/billing"] },
      { to: "/reports", label: "Reports & Analytics", icon: BarChart3, matchPaths: ["/reports"] },
      ...(user?.role === "SUPER_ADMIN"
        ? [{ to: "/admin", label: "User Management", icon: Users, matchPaths: ["/admin"] }]
        : []),
    ],
    [user?.role]
  );

  const pageTitle = ROUTE_TITLES[location.pathname] ?? "Operations";
  const activeBranch = branches.find((b) => b.id === currentBranchId);

  const renderSidebar = (isMobileDrawer = false) => {
    const isCollapsed = !isMobileDrawer && collapsed;
    return (
      <div className="flex h-full flex-col bg-[#101C32] text-slate-100 select-none">
        {/* Brand Header */}
        <div className="flex h-16 items-center justify-between border-b border-white/10 px-4">
          <div className={cn("flex items-center gap-2.5 overflow-hidden", isCollapsed && "justify-center w-full")}>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#087F5B] text-white shadow-sm">
              <Store className="h-5 w-5" />
            </div>
            {!isCollapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold tracking-tight text-white">FreshMart ERP</p>
                <p className="truncate text-[11px] text-slate-400">Multi-Branch Inventory</p>
              </div>
            )}
          </div>
          {isMobileDrawer && (
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"
              aria-label="Close navigation"
            >
              <X className="h-5 w-5" />
            </button>
          )}
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-4" aria-label="Primary Navigation">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = item.matchPaths.includes(location.pathname);
            return (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMobileOpen(false)}
                className={cn(
                  "group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                  isCollapsed && "justify-center px-2",
                  active
                    ? "bg-[#087F5B] text-white shadow-sm"
                    : "text-slate-300 hover:bg-white/10 hover:text-white"
                )}
              >
                <Icon className="h-[18px] w-[18px] shrink-0" />
                {!isCollapsed && <span className="truncate">{item.label}</span>}
                {isCollapsed && (
                  <span
                    role="tooltip"
                    className="pointer-events-none absolute left-full z-50 ml-3 hidden whitespace-nowrap rounded-md bg-[#0B1424] px-2.5 py-1.5 text-xs font-medium text-white shadow-lg ring-1 ring-white/10 group-hover:block"
                  >
                    {item.label}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        {/* Collapse Button + User Footer */}
        <div className="border-t border-white/10 p-3">
          {!isMobileDrawer && (
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              className={cn(
                "mb-2 flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-slate-300 transition-colors hover:bg-white/10 hover:text-white",
                isCollapsed && "justify-center"
              )}
              aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {isCollapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
              {!isCollapsed && <span>Collapse Sidebar</span>}
            </button>
          )}
          {!isCollapsed && (
            <div className="rounded-lg bg-white/5 px-3 py-2.5">
              <p className="truncate text-xs font-semibold text-white">{user?.full_name}</p>
              <p className="truncate text-[11px] text-slate-400">{user?.email}</p>
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="flex min-h-screen bg-[#F4F6F9] text-[#172B45]">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden shrink-0 transition-[width] duration-200 lg:block",
          collapsed ? "w-[72px]" : "w-64"
        )}
      >
        <div className="sticky top-0 h-screen">{renderSidebar(false)}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-[#101C32]/65" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-50 h-full w-72 max-w-[85vw]">{renderSidebar(true)}</aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {!isOnline && (
          <div
            className="flex items-center justify-center gap-2 bg-amber-600 px-4 py-2 text-xs font-medium text-white"
            role="alert"
          >
            <WifiOff className="h-4 w-4 shrink-0" />
            <span>
              Offline Read-Only Mode: Stock mutations, transfers, and billing actions require reconnection and server confirmation.
            </span>
          </div>
        )}

        {/* Top Navigation Bar */}
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
          <div className="flex h-16 items-center justify-between gap-3 px-4 sm:px-6">
            {/* Left: Mobile menu + Breadcrumb / Title */}
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
                aria-label="Open navigation"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="min-w-0">
                <div className="hidden items-center gap-1 text-[11px] font-medium text-slate-400 sm:flex">
                  <span>FreshMart ERP</span>
                  <ChevronRight className="h-3 w-3" />
                  <span className="text-slate-600">{pageTitle}</span>
                </div>
                <h1 className="truncate text-sm font-semibold text-[#172B45] sm:text-base">{pageTitle}</h1>
              </div>
            </div>

            {/* Center/Right Controls */}
            <div className="flex items-center gap-2.5 sm:gap-3">
              {/* Global Quick Search (Desktop) */}
              <form onSubmit={handleQuickSearch} className="relative hidden md:block md:w-56 xl:w-64">
                <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
                <Input
                  value={globalSearch}
                  onChange={(e) => setGlobalSearch(e.target.value)}
                  placeholder="Search SKU or product..."
                  className="h-9 bg-[#F4F6F9] pl-9 text-xs"
                  aria-label="Search SKU or product"
                />
              </form>

              {/* Branch Selector */}
              <div className="flex items-center gap-1.5">
                <Building2 className="hidden h-4 w-4 shrink-0 text-[#087F5B] sm:block" />
                <Select
                  value={currentBranchId}
                  onChange={(e) => setActiveBranchId(e.target.value)}
                  disabled={user?.role !== "SUPER_ADMIN" && branches.length <= 1}
                  aria-label="Active Branch"
                  className="h-9 max-w-[140px] text-xs font-medium sm:max-w-[210px]"
                >
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.code} — {b.name}
                    </option>
                  ))}
                </Select>
              </div>

              <Badge tone={isOnline ? "success" : "warning"} className="hidden sm:inline-flex">
                {isOnline ? "Live" : "Offline"}
              </Badge>

              {/* Notifications Popover */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setNotifOpen((v) => !v);
                    setProfileOpen(false);
                  }}
                  className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                  aria-label="Notifications"
                >
                  <Bell className="h-4 w-4" />
                  {notifications.length > 0 && (
                    <span className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white">
                      {notifications.length}
                    </span>
                  )}
                </button>

                {notifOpen && (
                  <div className="absolute top-11 right-0 z-40 w-80 rounded-xl border border-slate-200 bg-white p-3 shadow-xl">
                    <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-2">
                      <span className="text-xs font-semibold text-[#172B45]">
                        Unread Alerts ({notifications.length})
                      </span>
                      <div className="flex items-center gap-2">
                        {notifications.length > 0 && (
                          <button
                            type="button"
                            disabled={!isOnline || markAllReadMutation.isPending}
                            className="text-[11px] font-medium text-[#087F5B] hover:underline disabled:opacity-50"
                            onClick={() => markAllReadMutation.mutate()}
                          >
                            Mark all read
                          </button>
                        )}
                        <button
                          type="button"
                          className="text-xs text-slate-500 hover:text-[#172B45]"
                          onClick={() => setNotifOpen(false)}
                        >
                          Close
                        </button>
                      </div>
                    </div>
                    {notifications.length === 0 ? (
                      <p className="py-6 text-center text-xs text-slate-500">All caught up — no unread alerts.</p>
                    ) : (
                      <div className="max-h-72 space-y-2 overflow-y-auto">
                        {notifications.map((n) => (
                          <div key={n.id} className="rounded-lg border border-slate-100 bg-[#F4F6F9] p-2.5">
                            <div className="flex items-start justify-between gap-2">
                              <p className="text-xs font-semibold text-[#172B45]">{n.title}</p>
                              <Badge tone={n.severity === "CRITICAL" ? "danger" : "warning"}>{n.category}</Badge>
                            </div>
                            <p className="mt-1 text-xs text-slate-600">{n.message}</p>
                            <div className="mt-1.5 flex items-center justify-between">
                              <span className="text-[10px] text-slate-400">{formatDateTime(n.created_at)}</span>
                              <button
                                type="button"
                                disabled={!isOnline}
                                onClick={() => markReadMutation.mutate(n.id)}
                                className="text-[11px] font-medium text-[#087F5B] hover:underline disabled:opacity-50"
                              >
                                Mark read
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* User Profile Menu */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => {
                    setProfileOpen((v) => !v);
                    setNotifOpen(false);
                  }}
                  className="flex h-9 items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 text-left hover:bg-slate-50"
                  aria-label="User profile menu"
                >
                  <div className="flex h-6 w-6 items-center justify-center rounded-full bg-[#101C32] text-[11px] font-semibold text-white">
                    {user?.full_name?.charAt(0).toUpperCase() || "U"}
                  </div>
                  <div className="hidden text-left xl:block">
                    <p className="max-w-[110px] truncate text-xs font-semibold text-[#172B45]">{user?.full_name}</p>
                  </div>
                  <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
                </button>

                {profileOpen && (
                  <div className="absolute top-11 right-0 z-40 w-64 rounded-xl border border-slate-200 bg-white p-3 shadow-xl">
                    <div className="border-b border-slate-100 pb-2.5">
                      <p className="text-sm font-semibold text-[#172B45]">{user?.full_name}</p>
                      <p className="truncate text-xs text-slate-500">{user?.email}</p>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        <Badge tone={user?.role === "SUPER_ADMIN" ? "info" : "success"}>
                          {user?.role === "SUPER_ADMIN" ? "Super Admin" : "Branch Manager"}
                        </Badge>
                        {activeBranch && <Badge tone="neutral">{activeBranch.code}</Badge>}
                      </div>
                    </div>
                    <div className="mt-2 space-y-1">
                      <button
                        type="button"
                        onClick={() => {
                          setProfileOpen(false);
                          setSecurityModalOpen(true);
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-[#172B45] hover:bg-slate-100"
                      >
                        <KeyRound className="h-3.5 w-3.5 text-slate-500" />
                        Password & Active Sessions
                      </button>
                      <button
                        type="button"
                        onClick={handleLogout}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-rose-600 hover:bg-rose-50"
                      >
                        <LogOut className="h-3.5 w-3.5" />
                        Sign Out
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 p-4 sm:p-6">
          <Outlet context={{ branchId: currentBranchId, branches, isOnline }} />
        </main>
      </div>

      <AccountSecurityModal open={securityModalOpen} onClose={() => setSecurityModalOpen(false)} />
    </div>
  );
}
