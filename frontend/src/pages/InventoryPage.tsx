import { useEffect, useMemo, useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  Archive,
  ArrowUpDown,
  ClipboardCheck,
  DollarSign,
  Edit3,
  FolderPlus,
  GitCompare,
  Plus,
  ScanBarcode,
  Search,
  ShieldAlert,
  SlidersHorizontal,
} from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { toast } from "@/stores/toastStore";
import type {
  Branch,
  BranchInventoryItem,
  BranchProduct,
  Category,
  InventoryBatch,
  InventoryMovement,
  PaginatedResponse,
  PriceHistoryEntry,
  ProductEquivalence,
} from "@/types/api";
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
  Pagination,
  Select,
  Skeleton,
  Tabs,
} from "@/components/ui/primitives";
import { Modal } from "@/components/ui/Modal";
import { ConfirmDialog } from "@/components/ui/ConfirmDialog";
import { formatCurrency, formatDate, formatDateTime, formatNumber } from "@/utils/cn";

interface OutletCtx {
  branchId: string;
  branches: Branch[];
  isOnline: boolean;
}

const productSchema = z.object({
  product_name: z.string().min(1, "Product name is required"),
  sku: z.string().min(1, "SKU is required"),
  barcode: z.string().optional(),
  category_id: z.string().optional(),
  brand: z.string().optional(),
  unit_of_measure: z.enum(["PCS", "KG", "GRAM", "LITER", "ML", "PACK", "BOX", "DOZEN"]),
  purchase_price: z.string().min(1, "Purchase price is required"),
  selling_price: z.string().min(1, "Selling price is required"),
  tax_rate: z.string().default("0"),
  is_tax_inclusive: z.boolean().default(true),
  hsn_code: z.string().optional(),
  minimum_stock_level: z.string().default("0"),
  reorder_quantity: z.string().default("0"),
  is_expiry_tracked: z.boolean().default(false),
});

type ProductForm = z.infer<typeof productSchema>;
type SortField = "name" | "sku" | "available" | "price";

export function InventoryPage({ defaultTab }: { defaultTab?: string }) {
  const { branchId, branches, isOnline } = useOutletContext<OutletCtx>();
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();

  const initialTab = searchParams.get("tab") || defaultTab || "stock";
  const [activeTab, setActiveTab] = useState(initialTab);
  const [search, setSearch] = useState(searchParams.get("search") || "");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "in_stock" | "low" | "out">("all");
  const [sortField, setSortField] = useState<SortField>("name");
  const [sortAsc, setSortAsc] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 15;

  // Modals & targets
  const [productModalOpen, setProductModalOpen] = useState(false);
  const [editingProduct, setEditingProduct] = useState<BranchProduct | null>(null);
  const [archiveTarget, setArchiveTarget] = useState<BranchProduct | null>(null);
  const [categoryModalOpen, setCategoryModalOpen] = useState(false);
  const [catName, setCatName] = useState("");
  const [catDesc, setCatDesc] = useState("");

  const [priceTarget, setPriceTarget] = useState<BranchProduct | null>(null);
  const [newPurchasePrice, setNewPurchasePrice] = useState("");
  const [newSellingPrice, setNewSellingPrice] = useState("");
  const [priceReason, setPriceReason] = useState("");

  const [adjTarget, setAdjTarget] = useState<BranchInventoryItem | null>(null);
  const [adjType, setAdjType] = useState("OPENING_STOCK");
  const [adjDelta, setAdjDelta] = useState("");
  const [adjReason, setAdjReason] = useState("");

  const [reconModalOpen, setReconModalOpen] = useState(false);
  const [reconProdId, setReconProdId] = useState("");
  const [reconCounted, setReconCounted] = useState("");
  const [reconNotes, setReconNotes] = useState("");

  const [movPage, setMovPage] = useState(1);
  const [movTypeFilter, setMovTypeFilter] = useState("");
  const [batchDaysFilter, setBatchDaysFilter] = useState("");
  const [confirmIsolateOpen, setConfirmIsolateOpen] = useState(false);

  const [eqModalOpen, setEqModalOpen] = useState(false);
  const [eqCode, setEqCode] = useState("");
  const [eqSrcId, setEqSrcId] = useState("");
  const [eqDstId, setEqDstId] = useState("");
  const [eqFactor, setEqFactor] = useState("1");

  useEffect(() => {
    const q = searchParams.get("search");
    if (q !== null) setSearch(q);
    const t = searchParams.get("tab");
    if (t) setActiveTab(t);
  }, [searchParams]);

  const activeBranch = branches.find((b) => b.id === branchId);

  // Queries
  const {
    data: productsPage,
    isLoading: prodLoading,
    isError: prodError,
    error: prodErrObj,
    refetch: refetchProducts,
  } = useQuery({
    queryKey: ["branch-products", branchId],
    queryFn: async () =>
      (await apiClient.get<PaginatedResponse<BranchProduct>>(`/branches/${branchId}/products?page_size=200`)).data,
    enabled: !!branchId,
  });

  const { data: inventoryList = [], isLoading: invLoading } = useQuery({
    queryKey: ["branch-inventory", branchId],
    queryFn: async () => (await apiClient.get<BranchInventoryItem[]>(`/branches/${branchId}/inventory`)).data,
    enabled: !!branchId,
  });

  const { data: categories = [] } = useQuery({
    queryKey: ["branch-categories", branchId],
    queryFn: async () => (await apiClient.get<Category[]>(`/branches/${branchId}/categories`)).data,
    enabled: !!branchId,
  });

  const { data: movementsPage, isLoading: movLoading } = useQuery({
    queryKey: ["inventory-movements", branchId, movPage, movTypeFilter],
    queryFn: async () =>
      (
        await apiClient.get<PaginatedResponse<InventoryMovement>>(`/branches/${branchId}/inventory/movements`, {
          params: {
            page: movPage,
            page_size: 20,
            ...(movTypeFilter ? { movement_type: movTypeFilter } : {}),
          },
        })
      ).data,
    enabled: !!branchId && activeTab === "movements",
  });

  const { data: batches = [], isLoading: batchLoading } = useQuery({
    queryKey: ["batches", branchId, batchDaysFilter],
    queryFn: async () =>
      (
        await apiClient.get<InventoryBatch[]>(`/branches/${branchId}/batches`, {
          params: batchDaysFilter ? { expiring_within_days: Number(batchDaysFilter) } : {},
        })
      ).data,
    enabled: !!branchId && activeTab === "batches",
  });

  const { data: equivalences = [] } = useQuery({
    queryKey: ["product-equivalences"],
    queryFn: async () => (await apiClient.get<ProductEquivalence[]>("/product-equivalences")).data,
    enabled: activeTab === "equivalences",
  });

  const { data: priceHistory = [] } = useQuery({
    queryKey: ["price-history", branchId, priceTarget?.id],
    queryFn: async () =>
      (await apiClient.get<PriceHistoryEntry[]>(`/branches/${branchId}/prices/${priceTarget!.id}/history`)).data,
    enabled: !!branchId && !!priceTarget,
  });

  // Form
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<ProductForm>({
    resolver: zodResolver(productSchema),
    defaultValues: {
      unit_of_measure: "PCS",
      tax_rate: "5",
      is_tax_inclusive: true,
      minimum_stock_level: "5",
      reorder_quantity: "20",
      is_expiry_tracked: false,
    },
  });

  const openCreateModal = () => {
    setEditingProduct(null);
    reset({
      product_name: "",
      sku: "",
      barcode: "",
      category_id: "",
      brand: "",
      unit_of_measure: "PCS",
      purchase_price: "",
      selling_price: "",
      tax_rate: "5",
      is_tax_inclusive: true,
      hsn_code: "",
      minimum_stock_level: "5",
      reorder_quantity: "20",
      is_expiry_tracked: false,
    });
    setProductModalOpen(true);
  };

  const openEditModal = (p: BranchProduct) => {
    setEditingProduct(p);
    reset({
      product_name: p.product_name,
      sku: p.sku,
      barcode: p.barcode ?? "",
      category_id: p.category_id ?? "",
      brand: p.brand ?? "",
      unit_of_measure: p.unit_of_measure as ProductForm["unit_of_measure"],
      purchase_price: p.purchase_price,
      selling_price: p.selling_price,
      tax_rate: p.tax_rate,
      is_tax_inclusive: p.is_tax_inclusive,
      hsn_code: p.hsn_code ?? "",
      minimum_stock_level: p.minimum_stock_level,
      reorder_quantity: p.reorder_quantity,
      is_expiry_tracked: p.is_expiry_tracked,
    });
    setProductModalOpen(true);
  };

  // Mutations
  const saveProductMutation = useMutation({
    mutationFn: async (values: ProductForm) => {
      const payload = {
        ...values,
        category_id: values.category_id || null,
        barcode: values.barcode || null,
        brand: values.brand || null,
        hsn_code: values.hsn_code || null,
      };
      if (editingProduct) {
        return apiClient.put(`/branches/${branchId}/products/${editingProduct.id}`, payload);
      }
      return apiClient.post(`/branches/${branchId}/products`, payload);
    },
    onSuccess: () => {
      toast.success(editingProduct ? "Product updated" : "Product created");
      queryClient.invalidateQueries({ queryKey: ["branch-products", branchId] });
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      queryClient.invalidateQueries({ queryKey: ["branch-dashboard", branchId] });
      setProductModalOpen(false);
    },
    onError: (err) => toast.error("Failed to save product", getApiErrorMessage(err)),
  });

  const archiveMutation = useMutation({
    mutationFn: async (id: string) => apiClient.delete(`/branches/${branchId}/products/${id}`),
    onSuccess: () => {
      toast.success("Product archived", "Historical ledger entries remain intact.");
      queryClient.invalidateQueries({ queryKey: ["branch-products", branchId] });
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      setArchiveTarget(null);
    },
    onError: (err) => toast.error("Archive failed", getApiErrorMessage(err)),
  });

  const createCategoryMutation = useMutation({
    mutationFn: async () =>
      apiClient.post(`/branches/${branchId}/categories`, { name: catName, description: catDesc || null }),
    onSuccess: () => {
      toast.success("Category created");
      queryClient.invalidateQueries({ queryKey: ["branch-categories", branchId] });
      setCategoryModalOpen(false);
      setCatName("");
      setCatDesc("");
    },
    onError: (err) => toast.error("Category creation failed", getApiErrorMessage(err)),
  });

  const priceMutation = useMutation({
    mutationFn: async () =>
      apiClient.put(`/branches/${branchId}/prices/${priceTarget!.id}`, {
        purchase_price: newPurchasePrice,
        selling_price: newSellingPrice,
        tax_rate: priceTarget!.tax_rate,
        is_tax_inclusive: priceTarget!.is_tax_inclusive,
        change_reason: priceReason || "Branch price update",
      }),
    onSuccess: () => {
      toast.success("Branch price updated");
      queryClient.invalidateQueries({ queryKey: ["branch-products", branchId] });
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      queryClient.invalidateQueries({ queryKey: ["price-history", branchId, priceTarget?.id] });
      setPriceTarget(null);
    },
    onError: (err) => toast.error("Price update failed", getApiErrorMessage(err)),
  });

  const adjustMutation = useMutation({
    mutationFn: async () =>
      apiClient.post(`/branches/${branchId}/inventory/adjustments`, {
        branch_product_id: adjTarget!.branch_product_id,
        adjustment_type: adjType,
        quantity_delta: adjDelta,
        reason: adjReason,
      }),
    onSuccess: () => {
      toast.success("Inventory adjusted", "Immutable ledger movement recorded.");
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      queryClient.invalidateQueries({ queryKey: ["inventory-movements", branchId] });
      queryClient.invalidateQueries({ queryKey: ["branch-dashboard", branchId] });
      setAdjTarget(null);
      setAdjDelta("");
      setAdjReason("");
    },
    onError: (err) => toast.error("Adjustment rejected", getApiErrorMessage(err)),
  });

  const isolateMutation = useMutation({
    mutationFn: async () => apiClient.post(`/branches/${branchId}/batches/process-expiries?near_expiry_days=15`),
    onSuccess: (res) => {
      toast.success(
        "Expiry isolation complete",
        `Isolated ${res.data.expired_batches_isolated} batch(es) (${res.data.total_units_isolated} units).`
      );
      queryClient.invalidateQueries({ queryKey: ["batches", branchId] });
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      setConfirmIsolateOpen(false);
    },
    onError: (err) => toast.error("Expiry isolation failed", getApiErrorMessage(err)),
  });

  const reconMutation = useMutation({
    mutationFn: async () => {
      const created = await apiClient.post(`/branches/${branchId}/inventory/reconciliations`, {
        notes: reconNotes || "Physical cycle count",
        items: [{ branch_product_id: reconProdId, counted_quantity: reconCounted, reason: reconNotes || "Cycle count" }],
      });
      return apiClient.post(`/branches/${branchId}/inventory/reconciliations/${created.data.id}/approve`);
    },
    onSuccess: () => {
      toast.success("Reconciliation approved", "Stock variance posted to ledger.");
      queryClient.invalidateQueries({ queryKey: ["branch-inventory", branchId] });
      queryClient.invalidateQueries({ queryKey: ["inventory-movements", branchId] });
      setReconModalOpen(false);
      setReconProdId("");
      setReconCounted("");
      setReconNotes("");
    },
    onError: (err) => toast.error("Reconciliation failed", getApiErrorMessage(err)),
  });

  const createEqMutation = useMutation({
    mutationFn: async () =>
      apiClient.post("/product-equivalences", {
        common_product_code: eqCode || null,
        source_branch_product_id: eqSrcId,
        target_branch_product_id: eqDstId,
        conversion_factor: eqFactor,
        is_bidirectional: true,
      }),
    onSuccess: () => {
      toast.success("Equivalence mapping created");
      queryClient.invalidateQueries({ queryKey: ["product-equivalences"] });
      setEqModalOpen(false);
    },
    onError: (err) => toast.error("Mapping failed", getApiErrorMessage(err)),
  });

  // Merge products & inventory + filter & sort
  const categoryNameMap = useMemo(() => new Map(categories.map((c) => [c.id, c.name])), [categories]);
  const invByProdId = useMemo(() => new Map(inventoryList.map((i) => [i.branch_product_id, i])), [inventoryList]);
  const prodById = useMemo(
    () => new Map((productsPage?.items ?? []).map((p) => [p.id, p])),
    [productsPage?.items]
  );

  const mergedRows = useMemo(() => {
    const list = productsPage?.items ?? [];
    const q = search.trim().toLowerCase();
    const filtered = list.filter((p) => {
      const inv = invByProdId.get(p.id);
      const isOos = inv ? inv.is_out_of_stock : true;
      const isLow = inv ? inv.is_low_stock : true;
      if (statusFilter === "out" && !isOos) return false;
      if (statusFilter === "low" && (!isLow || isOos)) return false;
      if (statusFilter === "in_stock" && (isLow || isOos)) return false;
      if (categoryFilter && p.category_id !== categoryFilter) return false;
      if (q) {
        const hay = `${p.product_name} ${p.sku} ${p.barcode ?? ""} ${p.brand ?? ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    filtered.sort((a, b) => {
      const invA = invByProdId.get(a.id);
      const invB = invByProdId.get(b.id);
      let cmp = 0;
      if (sortField === "name") cmp = a.product_name.localeCompare(b.product_name);
      else if (sortField === "sku") cmp = a.sku.localeCompare(b.sku);
      else if (sortField === "available")
        cmp = Number(invA?.available_quantity ?? 0) - Number(invB?.available_quantity ?? 0);
      else if (sortField === "price") cmp = Number(a.selling_price) - Number(b.selling_price);
      return sortAsc ? cmp : -cmp;
    });
    return filtered;
  }, [productsPage?.items, invByProdId, search, categoryFilter, statusFilter, sortField, sortAsc]);

  const pagedRows = mergedRows.slice((page - 1) * pageSize, page * pageSize);

  const toggleSort = (field: SortField) => {
    if (sortField === field) setSortAsc((s) => !s);
    else {
      setSortField(field);
      setSortAsc(true);
    }
  };

  const handleTabChange = (nextTab: string) => {
    setActiveTab(nextTab);
    setSearchParams((prev) => {
      const p = new URLSearchParams(prev);
      p.set("tab", nextTab);
      return p;
    });
  };

  if (prodError) {
    return <ErrorState message={getApiErrorMessage(prodErrObj)} onRetry={() => refetchProducts()} />;
  }

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[#172B45]">
            Inventory & Catalog — {activeBranch?.code ?? "Branch"}
          </h2>
          <p className="text-xs text-slate-500">
            Total SKUs: <strong>{productsPage?.total ?? 0}</strong> · Branch-isolated pricing, stock ledger, and FEFO batches
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" disabled={!isOnline || !branchId} onClick={() => setCategoryModalOpen(true)}>
            <FolderPlus className="h-4 w-4" />
            Category
          </Button>
          <Button variant="outline" disabled={!isOnline || !branchId} onClick={() => setReconModalOpen(true)}>
            <ClipboardCheck className="h-4 w-4" />
            Cycle Count
          </Button>
          <Button disabled={!isOnline || !branchId} onClick={openCreateModal}>
            <Plus className="h-4 w-4" />
            Add Branch Product
          </Button>
        </div>
      </div>

      <Tabs
        active={activeTab}
        onChange={handleTabChange}
        tabs={[
          { id: "stock", label: "Stock & Products", count: mergedRows.length },
          { id: "movements", label: "Movement Ledger" },
          { id: "batches", label: "Batches & Expiry" },
          { id: "equivalences", label: "Cross-Branch Equivalences" },
        ]}
      />

      {/* TAB 1: Unified Stock & Products */}
      {activeTab === "stock" && (
        <Card>
          <CardHeader>
            <div className="flex w-full flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div className="flex flex-1 flex-wrap items-center gap-2.5">
                <div className="relative min-w-[220px] flex-1 max-w-sm">
                  <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
                  <Input
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setPage(1);
                    }}
                    placeholder="Search name, SKU, or scan barcode..."
                    className="pl-9"
                  />
                </div>
                <Select
                  value={categoryFilter}
                  onChange={(e) => {
                    setCategoryFilter(e.target.value);
                    setPage(1);
                  }}
                  className="w-44"
                  aria-label="Filter by category"
                >
                  <option value="">All Categories</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </Select>
                <Select
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value as typeof statusFilter);
                    setPage(1);
                  }}
                  className="w-40"
                  aria-label="Filter by stock status"
                >
                  <option value="all">All Statuses</option>
                  <option value="in_stock">In Stock</option>
                  <option value="low">Low Stock</option>
                  <option value="out">Out of Stock</option>
                </Select>
              </div>
              <div className="flex items-center gap-1.5 text-xs text-slate-500">
                <ScanBarcode className="h-4 w-4" />
                <span>Barcode scanner lookup ready</span>
              </div>
            </div>
          </CardHeader>

          <CardContent className="p-0">
            {prodLoading || invLoading ? (
              <div className="space-y-2 p-5">
                {[1, 2, 3, 4, 5].map((i) => (
                  <Skeleton key={i} className="h-11" />
                ))}
              </div>
            ) : pagedRows.length === 0 ? (
              <EmptyState
                title="No matching branch products"
                description="Try clearing search filters or add a new product to this branch catalog."
              />
            ) : (
              <>
                <div className="hidden overflow-x-auto md:block">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-3">
                          <button type="button" onClick={() => toggleSort("name")} className="inline-flex items-center gap-1 hover:text-[#172B45]">
                            Product <ArrowUpDown className="h-3 w-3" />
                          </button>
                        </th>
                        <th className="px-4 py-3">
                          <button type="button" onClick={() => toggleSort("sku")} className="inline-flex items-center gap-1 hover:text-[#172B45]">
                            SKU <ArrowUpDown className="h-3 w-3" />
                          </button>
                        </th>
                        <th className="px-4 py-3">Category</th>
                        <th className="px-4 py-3">Branch</th>
                        <th className="px-4 py-3">
                          <button type="button" onClick={() => toggleSort("available")} className="inline-flex items-center gap-1 hover:text-[#172B45]">
                            Available <ArrowUpDown className="h-3 w-3" />
                          </button>
                        </th>
                        <th className="px-4 py-3">Reorder Level</th>
                        <th className="px-4 py-3">
                          <button type="button" onClick={() => toggleSort("price")} className="inline-flex items-center gap-1 hover:text-[#172B45]">
                            Unit Price <ArrowUpDown className="h-3 w-3" />
                          </button>
                        </th>
                        <th className="px-4 py-3">Status</th>
                        <th className="px-4 py-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 text-xs">
                      {pagedRows.map((p) => {
                        const inv = invByProdId.get(p.id);
                        const avail = Number(inv?.available_quantity ?? 0);
                        const isOos = inv ? inv.is_out_of_stock : avail <= 0;
                        const isLow = inv ? inv.is_low_stock : false;
                        return (
                          <tr key={p.id} className="hover:bg-slate-50/80">
                            <td className="px-4 py-3">
                              <div className="font-semibold text-[#172B45]">{p.product_name}</div>
                              {p.barcode && <div className="text-[11px] text-slate-400">{p.barcode}</div>}
                            </td>
                            <td className="px-4 py-3 font-mono text-slate-600">{p.sku}</td>
                            <td className="px-4 py-3 text-slate-600">
                              {p.category_id ? categoryNameMap.get(p.category_id) || "—" : "Uncategorized"}
                            </td>
                            <td className="px-4 py-3 text-slate-600">{activeBranch?.code}</td>
                            <td className="px-4 py-3 font-semibold text-[#172B45]">
                              {formatNumber(avail)} {p.unit_of_measure}
                            </td>
                            <td className="px-4 py-3 text-slate-500">
                              {formatNumber(p.minimum_stock_level)} {p.unit_of_measure}
                            </td>
                            <td className="px-4 py-3 font-semibold text-[#172B45]">
                              {formatCurrency(p.selling_price)}
                            </td>
                            <td className="px-4 py-3">
                              {isOos ? (
                                <Badge tone="danger">Out of Stock</Badge>
                              ) : isLow ? (
                                <Badge tone="warning">Low Stock</Badge>
                              ) : (
                                <Badge tone="success">In Stock</Badge>
                              )}
                            </td>
                            <td className="px-4 py-3 text-right">
                              <div className="inline-flex items-center gap-1">
                                {inv && (
                                  <Button
                                    size="sm"
                                    variant="outline"
                                    disabled={!isOnline}
                                    onClick={() => setAdjTarget(inv)}
                                    title="Adjust Stock"
                                  >
                                    <SlidersHorizontal className="h-3.5 w-3.5" />
                                    Adjust
                                  </Button>
                                )}
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  disabled={!isOnline}
                                  onClick={() => {
                                    setPriceTarget(p);
                                    setNewPurchasePrice(p.purchase_price);
                                    setNewSellingPrice(p.selling_price);
                                    setPriceReason("");
                                  }}
                                  title="Branch Pricing"
                                >
                                  <DollarSign className="h-3.5 w-3.5" />
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  disabled={!isOnline}
                                  onClick={() => openEditModal(p)}
                                  title="Edit Product"
                                >
                                  <Edit3 className="h-3.5 w-3.5" />
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  disabled={!isOnline}
                                  onClick={() => setArchiveTarget(p)}
                                  title="Archive Product"
                                >
                                  <Archive className="h-3.5 w-3.5 text-rose-600" />
                                </Button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                {/* Mobile Cards */}
                <div className="divide-y divide-slate-100 md:hidden">
                  {pagedRows.map((p) => {
                    const inv = invByProdId.get(p.id);
                    const isOos = inv ? inv.is_out_of_stock : true;
                    const isLow = inv ? inv.is_low_stock : false;
                    return (
                      <div key={p.id} className="space-y-2.5 p-4">
                        <div className="flex items-start justify-between gap-2">
                          <div>
                            <p className="text-sm font-semibold text-[#172B45]">{p.product_name}</p>
                            <p className="text-xs text-slate-500">
                              {p.sku} · {formatCurrency(p.selling_price)}
                            </p>
                          </div>
                          {isOos ? (
                            <Badge tone="danger">Out of Stock</Badge>
                          ) : isLow ? (
                            <Badge tone="warning">Low Stock</Badge>
                          ) : (
                            <Badge tone="success">In Stock</Badge>
                          )}
                        </div>
                        <div className="flex items-center justify-between text-xs text-slate-600">
                          <span>
                            Available: <strong>{formatNumber(inv?.available_quantity ?? 0)}</strong> {p.unit_of_measure}
                          </span>
                          <div className="flex gap-1.5">
                            {inv && (
                              <Button size="sm" variant="outline" disabled={!isOnline} onClick={() => setAdjTarget(inv)}>
                                Adjust
                              </Button>
                            )}
                            <Button size="sm" variant="ghost" disabled={!isOnline} onClick={() => openEditModal(p)}>
                              Edit
                            </Button>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <Pagination page={page} pageSize={pageSize} total={mergedRows.length} onPageChange={setPage} />
              </>
            )}
          </CardContent>
        </Card>
      )}

      {/* TAB 2: Immutable Movement Ledger */}
      {activeTab === "movements" && (
        <Card>
          <CardHeader>
            <CardTitle>Immutable Inventory Movement Ledger</CardTitle>
            <Select
              value={movTypeFilter}
              onChange={(e) => {
                setMovTypeFilter(e.target.value);
                setMovPage(1);
              }}
              className="w-52"
              aria-label="Filter movement type"
            >
              <option value="">All Movement Types</option>
              {[
                "OPENING_STOCK",
                "PURCHASE_RECEIPT",
                "SALE",
                "SALES_RETURN",
                "PURCHASE_RETURN",
                "TRANSFER_OUT",
                "TRANSFER_IN",
                "DAMAGE",
                "EXPIRY",
                "STOCK_ADJUSTMENT",
                "STOCK_RESERVATION",
                "STOCK_RELEASE",
              ].map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </Select>
          </CardHeader>
          <CardContent className="p-0">
            {movLoading ? (
              <div className="space-y-2 p-5">
                {[1, 2, 3].map((i) => (
                  <Skeleton key={i} className="h-10" />
                ))}
              </div>
            ) : !movementsPage || movementsPage.items.length === 0 ? (
              <EmptyState title="No movements found" description="No ledger movements match this filter." />
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                      <tr>
                        <th className="px-4 py-3">Timestamp</th>
                        <th className="px-4 py-3">Product</th>
                        <th className="px-4 py-3">Type</th>
                        <th className="px-4 py-3">Delta</th>
                        <th className="px-4 py-3">Prev → New</th>
                        <th className="px-4 py-3">Reference</th>
                        <th className="px-4 py-3">Reason</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {movementsPage.items.map((mv) => {
                        const prod = prodById.get(mv.branch_product_id);
                        return (
                          <tr key={mv.id} className="hover:bg-slate-50">
                            <td className="px-4 py-3 text-slate-500">{formatDateTime(mv.created_at)}</td>
                            <td className="px-4 py-3 font-medium text-[#172B45]">
                              {prod ? `${prod.product_name} (${prod.sku})` : mv.branch_product_id.slice(0, 8)}
                            </td>
                            <td className="px-4 py-3">
                              <Badge tone={Number(mv.quantity_change) >= 0 ? "success" : "warning"}>
                                {mv.movement_type}
                              </Badge>
                            </td>
                            <td className="px-4 py-3 font-semibold">{formatNumber(mv.quantity_change)}</td>
                            <td className="px-4 py-3 text-slate-600">
                              {formatNumber(mv.previous_quantity)} → {formatNumber(mv.resulting_quantity)}
                            </td>
                            <td className="px-4 py-3 font-mono text-slate-500">{mv.reference_id}</td>
                            <td className="px-4 py-3 text-slate-600">{mv.reason || "—"}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <Pagination page={movPage} pageSize={20} total={movementsPage.total} onPageChange={setMovPage} />
              </>
            )}
          </CardContent>
        </Card>
      )}

      {/* TAB 3: Batches & FEFO Expiry */}
      {activeTab === "batches" && (
        <Card>
          <CardHeader>
            <CardTitle>Batch Tracking & FEFO Expiry Isolation</CardTitle>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant={batchDaysFilter === "" ? "primary" : "outline"} onClick={() => setBatchDaysFilter("")}>
                All
              </Button>
              <Button size="sm" variant={batchDaysFilter === "15" ? "primary" : "outline"} onClick={() => setBatchDaysFilter("15")}>
                Expiring ≤ 15 Days
              </Button>
              <Button size="sm" variant="danger" disabled={!isOnline} onClick={() => setConfirmIsolateOpen(true)}>
                <ShieldAlert className="h-3.5 w-3.5" />
                Isolate Expired Batches
              </Button>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            {batchLoading ? (
              <div className="p-5">
                <Skeleton className="h-24" />
              </div>
            ) : batches.length === 0 ? (
              <EmptyState title="No tracked batches" description="Batches created during goods receipt appear here in FEFO order." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Batch #</th>
                      <th className="px-4 py-3">Product</th>
                      <th className="px-4 py-3">Expiry Date</th>
                      <th className="px-4 py-3">Days Left</th>
                      <th className="px-4 py-3">Remaining / Received</th>
                      <th className="px-4 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {batches.map((b) => {
                      const prod = prodById.get(b.branch_product_id);
                      return (
                        <tr key={b.id} className="hover:bg-slate-50">
                          <td className="px-4 py-3 font-semibold text-[#172B45]">{b.batch_number}</td>
                          <td className="px-4 py-3">{prod ? prod.product_name : b.branch_product_id.slice(0, 8)}</td>
                          <td className="px-4 py-3">{formatDate(b.expiry_date)}</td>
                          <td className="px-4 py-3">{b.days_to_expiry ?? "—"}</td>
                          <td className="px-4 py-3">
                            <strong>{formatNumber(b.remaining_quantity)}</strong> / {formatNumber(b.received_quantity)}
                          </td>
                          <td className="px-4 py-3">
                            <Badge tone={b.status === "EXPIRED" ? "danger" : b.status === "NEAR_EXPIRY" ? "warning" : "success"}>
                              {b.status}
                            </Badge>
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

      {/* TAB 4: Cross-Branch Equivalences */}
      {activeTab === "equivalences" && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <GitCompare className="h-4 w-4 text-[#087F5B]" />
              <CardTitle>Cross-Branch Product Equivalences ({equivalences.length})</CardTitle>
            </div>
            <Button size="sm" disabled={!isOnline} onClick={() => setEqModalOpen(true)}>
              <Plus className="h-3.5 w-3.5" />
              Add Equivalence
            </Button>
          </CardHeader>
          <CardContent>
            {equivalences.length === 0 ? (
              <EmptyState
                title="No equivalence mappings"
                description="Link compatible products across branches to enable validated stock transfers."
              />
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {equivalences.map((eq) => (
                  <div key={eq.id} className="rounded-lg border border-slate-200 p-3.5 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#172B45]">
                        {eq.common_product_code || "Cross-Branch Mapping"}
                      </span>
                      <Badge tone="info">{eq.is_bidirectional ? "Bidirectional" : "One-way"}</Badge>
                    </div>
                    <p className="mt-1.5 text-slate-500">
                      Source: <span className="font-mono">{eq.source_branch_product_id.slice(0, 8)}</span> → Target:{" "}
                      <span className="font-mono">{eq.target_branch_product_id.slice(0, 8)}</span> (Factor:{" "}
                      {eq.conversion_factor})
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Create / Edit Product Modal */}
      <Modal
        open={productModalOpen}
        onClose={() => setProductModalOpen(false)}
        title={editingProduct ? `Edit Product — ${editingProduct.sku}` : "Create Branch Product"}
        subtitle={`Applies strictly to ${activeBranch?.code ?? "this branch"}`}
        size="lg"
      >
        <form onSubmit={handleSubmit((v) => saveProductMutation.mutate(v))} className="space-y-4">
          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <FormField label="Product Name" error={errors.product_name?.message} required>
                <Input {...register("product_name")} placeholder="e.g. Organic Basmati Rice 5kg" />
              </FormField>
            </div>
            <FormField label="Branch SKU" error={errors.sku?.message} required>
              <Input {...register("sku")} placeholder="RICE-5KG" />
            </FormField>
            <FormField label="Barcode">
              <Input {...register("barcode")} placeholder="8901234567890" />
            </FormField>
            <FormField label="Category">
              <Select {...register("category_id")}>
                <option value="">Uncategorized</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label="Unit of Measure" required>
              <Select {...register("unit_of_measure")}>
                {["PCS", "KG", "GRAM", "LITER", "ML", "PACK", "BOX", "DOZEN"].map((u) => (
                  <option key={u} value={u}>
                    {u}
                  </option>
                ))}
              </Select>
            </FormField>
            {!editingProduct && (
              <>
                <FormField label="Purchase Price" error={errors.purchase_price?.message} required>
                  <Input type="number" step="0.01" {...register("purchase_price")} />
                </FormField>
                <FormField label="Selling Price" error={errors.selling_price?.message} required>
                  <Input type="number" step="0.01" {...register("selling_price")} />
                </FormField>
                <FormField label="Tax Rate (%)">
                  <Input type="number" step="0.01" {...register("tax_rate")} />
                </FormField>
              </>
            )}
            <FormField label="HSN Code">
              <Input {...register("hsn_code")} placeholder="1006" />
            </FormField>
            <FormField label="Minimum Stock Level">
              <Input type="number" step="0.01" {...register("minimum_stock_level")} />
            </FormField>
            <FormField label="Reorder Quantity">
              <Input type="number" step="0.01" {...register("reorder_quantity")} />
            </FormField>
          </div>

          <label className="flex items-center gap-2 text-xs font-medium text-[#172B45]">
            <input type="checkbox" {...register("is_expiry_tracked")} />
            Track batch numbers & expiry dates
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setProductModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={!isOnline || saveProductMutation.isPending}>
              {saveProductMutation.isPending ? "Saving..." : editingProduct ? "Save Changes" : "Create Product"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Price & Price History Modal */}
      <Modal
        open={!!priceTarget}
        onClose={() => setPriceTarget(null)}
        title={`Branch Pricing — ${priceTarget?.product_name ?? ""}`}
        size="lg"
      >
        <div className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <FormField label="Purchase Price" required>
              <Input type="number" step="0.01" value={newPurchasePrice} onChange={(e) => setNewPurchasePrice(e.target.value)} />
            </FormField>
            <FormField label="Selling Price" required>
              <Input type="number" step="0.01" value={newSellingPrice} onChange={(e) => setNewSellingPrice(e.target.value)} />
            </FormField>
            <FormField label="Change Reason">
              <Input value={priceReason} onChange={(e) => setPriceReason(e.target.value)} placeholder="Supplier update" />
            </FormField>
          </div>
          <div className="flex justify-end">
            <Button disabled={!isOnline || priceMutation.isPending} onClick={() => priceMutation.mutate()}>
              {priceMutation.isPending ? "Updating..." : "Save Branch Price"}
            </Button>
          </div>

          <div className="border-t border-slate-100 pt-3">
            <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Price Audit History</h4>
            <div className="max-h-48 space-y-1.5 overflow-y-auto text-xs">
              {priceHistory.map((h) => (
                <div key={h.id} className="flex items-center justify-between rounded-lg bg-[#F4F6F9] px-3 py-2">
                  <span>
                    Selling: {h.old_selling_price ?? "—"} → <strong>{h.new_selling_price}</strong> ({h.change_reason || "Update"})
                  </span>
                  <span className="text-slate-400">{formatDateTime(h.created_at)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </Modal>

      {/* Stock Adjustment Modal */}
      <Modal
        open={!!adjTarget}
        onClose={() => setAdjTarget(null)}
        title={`Adjust Stock — ${adjTarget?.product_name ?? ""}`}
        subtitle={`Current available: ${adjTarget?.available_quantity ?? 0} ${adjTarget?.unit_of_measure ?? ""}`}
        size="sm"
      >
        <div className="space-y-3">
          <FormField label="Movement Type" required>
            <Select value={adjType} onChange={(e) => setAdjType(e.target.value)}>
              <option value="OPENING_STOCK">Opening Stock (+)</option>
              <option value="STOCK_ADJUSTMENT">Stock Adjustment (+/-)</option>
              <option value="DAMAGE">Mark Damaged</option>
              <option value="EXPIRY">Mark Expired</option>
            </Select>
          </FormField>
          <FormField label="Quantity" required>
            <Input type="number" step="0.01" value={adjDelta} onChange={(e) => setAdjDelta(e.target.value)} placeholder="e.g. 20 or -2" />
          </FormField>
          <FormField label="Audit Reason" required>
            <Input value={adjReason} onChange={(e) => setAdjReason(e.target.value)} placeholder="Required audit justification" />
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setAdjTarget(null)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || adjustMutation.isPending || !adjDelta || adjReason.length < 3} onClick={() => adjustMutation.mutate()}>
              Commit Adjustment
            </Button>
          </div>
        </div>
      </Modal>

      {/* Create Category Modal */}
      <Modal open={categoryModalOpen} onClose={() => setCategoryModalOpen(false)} title="Create Branch Category" size="sm">
        <div className="space-y-3">
          <FormField label="Category Name" required>
            <Input value={catName} onChange={(e) => setCatName(e.target.value)} placeholder="e.g. Dairy & Beverages" />
          </FormField>
          <FormField label="Description">
            <Input value={catDesc} onChange={(e) => setCatDesc(e.target.value)} placeholder="Optional notes" />
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setCategoryModalOpen(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || !catName.trim()} onClick={() => createCategoryMutation.mutate()}>
              Create Category
            </Button>
          </div>
        </div>
      </Modal>

      {/* Physical Cycle Count Reconciliation Modal */}
      <Modal open={reconModalOpen} onClose={() => setReconModalOpen(false)} title="Submit & Approve Cycle Count" size="sm">
        <div className="space-y-3">
          <FormField label="Branch Product" required>
            <Select value={reconProdId} onChange={(e) => setReconProdId(e.target.value)}>
              <option value="">Select product...</option>
              {(productsPage?.items ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.sku} — {p.product_name}
                </option>
              ))}
            </Select>
          </FormField>
          <FormField label="Physical Counted Quantity" required>
            <Input type="number" step="0.01" value={reconCounted} onChange={(e) => setReconCounted(e.target.value)} />
          </FormField>
          <FormField label="Reconciliation Notes">
            <Input value={reconNotes} onChange={(e) => setReconNotes(e.target.value)} placeholder="Weekly physical count" />
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setReconModalOpen(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || !reconProdId || reconCounted === "" || reconMutation.isPending} onClick={() => reconMutation.mutate()}>
              Approve Count
            </Button>
          </div>
        </div>
      </Modal>

      {/* Add Equivalence Modal */}
      <Modal open={eqModalOpen} onClose={() => setEqModalOpen(false)} title="Map Cross-Branch Equivalent Products" size="sm">
        <div className="space-y-3">
          <FormField label="Common Product Code">
            <Input value={eqCode} onChange={(e) => setEqCode(e.target.value)} placeholder="e.g. COM-RICE-5KG" />
          </FormField>
          <FormField label="Source Branch Product ID" required>
            <Input value={eqSrcId} onChange={(e) => setEqSrcId(e.target.value)} placeholder="UUID" />
          </FormField>
          <FormField label="Target Branch Product ID" required>
            <Input value={eqDstId} onChange={(e) => setEqDstId(e.target.value)} placeholder="UUID" />
          </FormField>
          <FormField label="Unit Conversion Factor" required>
            <Input type="number" step="0.0001" value={eqFactor} onChange={(e) => setEqFactor(e.target.value)} />
          </FormField>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setEqModalOpen(false)}>
              Cancel
            </Button>
            <Button disabled={!isOnline || !eqSrcId || !eqDstId} onClick={() => createEqMutation.mutate()}>
              Save Mapping
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={!!archiveTarget}
        onClose={() => setArchiveTarget(null)}
        onConfirm={() => archiveTarget && archiveMutation.mutate(archiveTarget.id)}
        title="Archive Branch Product"
        description={`Archive "${archiveTarget?.product_name}" (${archiveTarget?.sku})? Historical sales and ledger records will remain preserved.`}
        confirmLabel="Archive Product"
        loading={archiveMutation.isPending}
      />

      <ConfirmDialog
        open={confirmIsolateOpen}
        onClose={() => setConfirmIsolateOpen(false)}
        onConfirm={() => isolateMutation.mutate()}
        title="Isolate Expired Batches"
        description="This will move all remaining units from expired batches into expired stock and deduct them from available inventory."
        confirmLabel="Isolate Expired Stock"
        loading={isolateMutation.isPending}
      />
    </div>
  );
}
