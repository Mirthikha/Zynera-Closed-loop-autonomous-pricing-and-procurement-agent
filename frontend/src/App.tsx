import { useEffect, useMemo, useState } from "react";
import AgentWorkflow from "./components/AgentWorkflow";
import { Sidebar, type TabId } from "./components/Sidebar";
import {
  TrendingUp,
  IndianRupee,
  PackageX,
  CheckCircle2,
  AlertTriangle,
  Sparkles,
  ShoppingCart,
  Bot,
  ShieldCheck,
  Settings,
  BarChart3,
  ArrowRight,
  Check,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  type ApprovalItem,
  type DashboardPayload,
  type InvoiceRecord,
  type OwnerSettings,
  checkoutCart,
  decideApproval,
  fetchDashboard,
  fetchInvoices,
  fetchOwnerSettings,
  importProductsCsv,
  resetSim,
  saveOwnerSettings,
  stepSim,
  upsertProduct,
} from "./api";
import Login, { type UserRole } from "./Login";

const SCENARIOS = [
  { id: "heatwave", label: "Summer Heatwave" },
  { id: "cost_spike", label: "Wholesale Cost Spike" },
  { id: "expiry_evening", label: "Evening Expiry Clearance" },
  { id: "winter_chill", label: "Winter Chill" },
];

function verdictBadgeClass(verdict: string): string {
  switch (verdict.toLowerCase()) {
    case "auto":
    case "approved":
      return "bg-[#ecfdf5] text-[#047857] border border-[#a7f3d0]";
    case "ask_owner":
      return "bg-[#fff1ec] text-[#e06d53] border border-[#fed7cc]";
    case "block":
    case "rejected":
      return "bg-[#fff1f2] text-[#9f1239] border border-[#fecdd3]";
    default:
      return "bg-[#e2e8f0] text-[#475569] border border-[#e2e8f0]";
  }
}

function formatMoney(value: number, currency: string): string {
  return `${currency} ${value.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export default function App() {
  const [user, setUser] = useState<{ role: UserRole; name: string } | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("dashboard");

  const [data, setData] = useState<DashboardPayload | null>(null);
  const [invoices, setInvoices] = useState<InvoiceRecord[]>([]);
  const [settings, setSettings] = useState<OwnerSettings | null>(null);
  const [scenarioId, setScenarioId] = useState("heatwave");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // POS Billing state
  const [cart, setCart] = useState<Record<string, number>>({});
  const [customerNote, setCustomerNote] = useState("");
  const [billingSearch, setBillingSearch] = useState("");

  // Catalog filter state
  const [catalogSearch, setCatalogSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [stockFilter, setStockFilter] = useState<"all" | "low" | "expiry" | "out">("all");

  // Add/Edit Product form state
  const [newSku, setNewSku] = useState({
    sku_id: "",
    name: "",
    category: "grocery",
    unit_cost: "",
    current_price: "",
    mrp: "",
    base_daily_velocity: "10",
    current_inventory: "30",
    storage_capacity: "100",
    safety_stock: "10",
    shelf_life_days: "",
  });

  useEffect(() => {
    fetchDashboard()
      .then((payload) => {
        setData(payload);
        setScenarioId(payload.state.scenario.scenario_id);
      })
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));

    fetchInvoices()
      .then((res) => setInvoices(res.invoices))
      .catch(() => {});

    fetchOwnerSettings()
      .then((res) => setSettings(res.settings))
      .catch(() => {});
  }, []);

  function flashNotice(msg: string) {
    setNotice(msg);
    setTimeout(() => setNotice(null), 4000);
  }

  async function handleStep() {
    setBusy(true);
    setError(null);
    try {
      const payload = await stepSim();
      setData(payload);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleReset(targetScenario = scenarioId) {
    setBusy(true);
    setError(null);
    try {
      const payload = await resetSim(targetScenario);
      setData(payload);
      setScenarioId(targetScenario);
      setCart({});
      const inv = await fetchInvoices();
      setInvoices(inv.invoices);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleDecision(id: number, decision: "approve" | "reject") {
    setBusy(true);
    setError(null);
    try {
      const payload = await decideApproval(id, decision);
      setData(payload);
      flashNotice(`Approval #${id} ${decision}d.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  function updateCartQty(skuId: string, delta: number, maxStock: number) {
    setCart((prev) => {
      const next = (prev[skuId] || 0) + delta;
      if (next <= 0) {
        const copy = { ...prev };
        delete copy[skuId];
        return copy;
      }
      return { ...prev, [skuId]: Math.min(next, maxStock) };
    });
  }

  async function handleCheckout() {
    const items = Object.entries(cart)
      .filter(([, qty]) => qty > 0)
      .map(([sku_id, quantity]) => ({ sku_id, quantity }));
    if (items.length === 0) return;

    setBusy(true);
    setError(null);
    try {
      const res = await checkoutCart(items, customerNote);
      setData({
        state: res.state,
        approvals: res.approvals,
        audit_logs: res.audit_logs,
      });
      setInvoices(res.invoices);
      setCart({});
      setCustomerNote("");
      flashNotice(`Bill ${res.invoice.invoice_number} completed!`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleAddProduct(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const shelf = newSku.shelf_life_days ? Number(newSku.shelf_life_days) : null;
      const res = await upsertProduct({
        sku_id: newSku.sku_id.trim(),
        name: newSku.name.trim(),
        category: newSku.category.trim(),
        unit_cost: Number(newSku.unit_cost),
        current_price: Number(newSku.current_price),
        mrp: newSku.mrp ? Number(newSku.mrp) : null,
        base_daily_velocity: Number(newSku.base_daily_velocity),
        current_inventory: Number(newSku.current_inventory),
        storage_capacity: Number(newSku.storage_capacity),
        safety_stock: Number(newSku.safety_stock),
        shelf_life_days: shelf,
        days_to_expiry: shelf,
      });
      setData((prev) =>
        prev ? { ...prev, state: res.state, audit_logs: res.audit_logs } : prev
      );
      setNewSku({
        sku_id: "",
        name: "",
        category: "grocery",
        unit_cost: "",
        current_price: "",
        mrp: "",
        base_daily_velocity: "10",
        current_inventory: "30",
        storage_capacity: "100",
        safety_stock: "10",
        shelf_life_days: "",
      });
      flashNotice("Product saved to catalog.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleCsvUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const res = await importProductsCsv(file);
      setData((prev) =>
        prev ? { ...prev, state: res.state, audit_logs: res.audit_logs } : prev
      );
      flashNotice(`Imported ${res.imported_count} product(s) from CSV.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  async function handleSaveSettings(e: React.FormEvent) {
    e.preventDefault();
    if (!settings) return;
    setBusy(true);
    setError(null);
    try {
      const res = await saveOwnerSettings(settings);
      setSettings(res.settings);
      setData((prev) =>
        prev
          ? {
              ...prev,
              state: {
                ...prev.state,
                store: {
                  ...prev.state.store,
                  name: res.settings.store_name,
                  latitude: res.settings.latitude,
                  longitude: res.settings.longitude,
                },
              },
            }
          : prev
      );
      flashNotice("Owner settings & guardrails saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  const categories = useMemo(() => {
    if (!data) return ["all"];
    const set = new Set(data.state.skus.map((s) => s.category));
    return ["all", ...Array.from(set)];
  }, [data]);

  const filteredCatalog = useMemo(() => {
    if (!data) return [];
    const q = catalogSearch.trim().toLowerCase();
    return data.state.skus.filter((sku) => {
      const matchesSearch =
        !q || sku.name.toLowerCase().includes(q) || sku.sku_id.toLowerCase().includes(q);
      const matchesCategory = categoryFilter === "all" || sku.category === categoryFilter;
      const matchesStock =
        stockFilter === "all" ||
        (stockFilter === "out" && sku.current_inventory === 0) ||
        (stockFilter === "low" &&
          sku.current_inventory > 0 &&
          sku.current_inventory <= sku.safety_stock * 1.5) ||
        (stockFilter === "expiry" &&
          sku.days_to_expiry !== null &&
          sku.days_to_expiry <= 2);
      return matchesSearch && matchesCategory && matchesStock;
    });
  }, [data, catalogSearch, categoryFilter, stockFilter]);

  if (!user) {
    return (
      <Login
        onLogin={(role, name) => {
          setUser({ role, name });
          setActiveTab(role === "cashier" ? "billing" : "dashboard");
        }}
      />
    );
  }

  if (error && !data) {
    return (
      <div className="min-h-screen bg-[#f4f6fa] text-[#0f172a] flex items-center justify-center p-6">
        <div className="max-w-md rounded-xl border border-[#fecdd3] bg-white p-6 shadow-sm">
          <h1 className="text-lg font-semibold text-[#9f1239]">Backend Connection Error</h1>
          <p className="mt-2 text-sm text-[#475569]">{error}</p>
          <p className="mt-2 text-xs text-[#64748b]">
            Make sure FastAPI is running on port 8000 and refresh the page.
          </p>
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="min-h-screen bg-[#f4f6fa] text-[#64748b] flex items-center justify-center">
        Loading Zynera Control Room...
      </div>
    );
  }

  const { state, approvals, audit_logs } = data;
  const currency = state.store.currency;
  const totalProfit = state.ledger.total_revenue - state.ledger.total_cogs;
  const pendingApprovals: ApprovalItem[] = approvals.filter((a) => a.status === "pending");
  const isFinished = state.clock.tick >= state.clock.total_ticks;

  const autoCount = audit_logs.filter((l) => l.verdict === "auto").length;
  const blockCount = audit_logs.filter((l) => l.verdict === "block").length;

  const cartLines = Object.entries(cart)
    .map(([skuId, qty]) => {
      const sku = state.skus.find((s) => s.sku_id === skuId);
      return sku ? { sku, qty, subtotal: sku.current_price * qty } : null;
    })
    .filter(Boolean) as { sku: typeof state.skus[number]; qty: number; subtotal: number }[];
  const cartTotal = cartLines.reduce((acc, l) => acc + l.subtotal, 0);

  const visibleTabs: { id: TabId; label: string }[] =
    user.role === "owner"
      ? [
          { id: "dashboard", label: "Dashboard" },
          { id: "billing", label: "POS Billing" },
          { id: "catalog", label: "All Items" },
          { id: "settings", label: "Owner Settings" },
        ]
      : [
          { id: "billing", label: "POS Billing" },
          { id: "catalog", label: "All Items" },
        ];

  return (
    <div className="flex min-h-screen bg-[#f4f6fa] text-[#0f172a]">
      {/* Left Sidebar Navigation */}
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        storeName={state.store.name}
        tabs={visibleTabs}
      />

      {/* Right Content Area */}
      <div className="flex-1 min-w-0 flex flex-col pl-56">
        {/* Top Bar (Controls Only) */}
        <header className="border-b border-[#e2e8f0] bg-[#ffffff]/95 backdrop-blur sticky top-0 z-10">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2.5 flex-wrap">
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-[#ecfdf5] text-[#047857] border border-[#a7f3d0] font-medium">
                  Tick {state.clock.tick} / {state.clock.total_ticks}
                </span>
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-[#f1f5f9] text-[#475569] border border-[#e2e8f0]">
                  {state.weather.condition} ({state.weather.multiplier.toFixed(2)}x)
                  {state.weather.temperature_c != null ? ` · ${state.weather.temperature_c}°C` : ""}
                </span>
              </div>
              <p className="text-xs text-[#64748b] mt-0.5">
                Signed in as <span className="font-medium">{user.name}</span>
              </p>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              {user.role === "owner" && (
                <>
                  <select
                    value={scenarioId}
                    disabled={busy}
                    onChange={(e) => handleReset(e.target.value)}
                    className="rounded-lg bg-white border border-[#e2e8f0] text-xs px-2.5 py-2 text-[#0f172a]"
                  >
                    {SCENARIOS.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={handleStep}
                    disabled={busy || isFinished}
                    className="rounded-lg bg-[#27235C] hover:bg-[#1e1a4a] disabled:bg-[#cbd5e1] px-3.5 py-2 text-xs font-medium text-white transition"
                  >
                    {isFinished ? "Complete" : busy ? "Running..." : "Run Next Tick"}
                  </button>
                  <button
                    onClick={() => handleReset(scenarioId)}
                    disabled={busy}
                    className="rounded-lg bg-white hover:bg-[#f1f5f9] border border-[#e2e8f0] px-3 py-2 text-xs text-[#334155]"
                  >
                    Reset
                  </button>
                </>
              )}
              <button
                onClick={() => setUser(null)}
                className="rounded-lg bg-[#e2e8f0] hover:bg-[#cbd5e1] px-3 py-2 text-xs text-[#334155]"
              >
                Sign Out
              </button>
            </div>
          </div>
        </header>

        <main className="max-w-7xl w-full mx-auto px-4 sm:px-6 py-6 space-y-6">
          {error && (
            <div className="rounded-lg border border-[#fecdd3] bg-[#fff1f2] px-4 py-2.5 text-sm text-[#9f1239]">
              {error}
            </div>
          )}
          {notice && (
            <div className="rounded-lg border border-[#a7f3d0] bg-[#ecfdf5] px-4 py-2.5 text-sm text-[#047857]">
              {notice}
            </div>
          )}

          {/* ==================== DASHBOARD TAB ==================== */}
          {activeTab === "dashboard" && (
            <>
              {state.last_events.length > 0 && (
                <div className="rounded-lg border border-[#fed7cc] bg-[#fff1ec] px-4 py-2.5 text-sm text-[#c2410c]">
                  <span className="font-semibold">Active Shock: </span>
                  {state.last_events.join(" · ")}
                </div>
              )}

               {/* KPI Strip */}
              <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {/* Total Revenue */}
                <div className="rounded-2xl border border-[#d1fae5] bg-[#f0fdf4] p-4 flex items-center gap-3.5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
                  <div className="w-12 h-12 rounded-full bg-[#dcfce7] flex items-center justify-center shrink-0">
                    <TrendingUp className="w-6 h-6 text-[#15803d]" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[#1e1b4b]">Total Revenue</div>
                    <div className="text-xl font-bold text-[#0f172a] leading-tight mt-0.5 truncate">
                      {formatMoney(state.ledger.total_revenue, currency)}
                    </div>
                    <div className="text-[11px] text-[#64748b] mt-0.5">
                      Tick {state.clock.tick} cumulative
                    </div>
                  </div>
                </div>

                {/* Gross Profit */}
                <div className="rounded-2xl border border-[#dbeafe] bg-[#eff6ff] p-4 flex items-center gap-3.5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
                  <div className="w-12 h-12 rounded-full bg-[#fef3c7] flex items-center justify-center shrink-0">
                    <IndianRupee className="w-6 h-6 text-[#b45309]" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[#1e1b4b]">Gross Profit</div>
                    <div className="text-xl font-bold text-[#1e1b4b] leading-tight mt-0.5 truncate">
                      {formatMoney(totalProfit, currency)}
                    </div>
                    <div className="text-[11px] text-[#059669] font-medium mt-0.5">
                      {state.ledger.total_revenue > 0
                        ? `${((totalProfit / state.ledger.total_revenue) * 100).toFixed(1)}% margin`
                        : "Ready to simulate"}
                    </div>
                  </div>
                </div>

                {/* Stockout Units */}
                <div className="rounded-2xl border border-[#fed7aa] bg-[#fff7ed] p-4 flex items-center gap-3.5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
                  <div className="w-12 h-12 rounded-full bg-[#ffedd5] flex items-center justify-center shrink-0">
                    <PackageX className="w-6 h-6 text-[#c2410c]" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[#1e1b4b]">Stockout Units</div>
                    <div className="text-xl font-bold text-[#b91c1c] leading-tight mt-0.5">
                      {state.ledger.total_stockouts}
                    </div>
                    <div className="text-[11px] font-medium text-[#c2410c] mt-0.5 flex items-center gap-1">
                      {state.ledger.total_stockouts > 0 ? (
                        <>
                          <AlertTriangle className="w-3 h-3" />
                          <span>Needs attention</span>
                        </>
                      ) : (
                        <span className="text-[#059669]">All stocked</span>
                      )}
                    </div>
                  </div>
                </div>

                {/* Pending Approvals */}
                <div className="rounded-2xl border border-[#e9d5ff] bg-[#f5f3ff] p-4 flex items-center gap-3.5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
                  <div className="w-12 h-12 rounded-full bg-[#ede9fe] flex items-center justify-center shrink-0">
                    <CheckCircle2 className="w-6 h-6 text-[#6d28d9]" />
                  </div>
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[#1e1b4b]">Pending Approvals</div>
                    <div className="text-xl font-bold text-[#d97706] leading-tight mt-0.5">
                      {pendingApprovals.length}
                    </div>
                    <div className="text-[11px] text-[#4338ca] font-medium mt-0.5">
                      {pendingApprovals.length > 0 ? "Review required" : "Queue clear"}
                    </div>
                  </div>
                </div>
              </section>

              {/* Store Workflow Progress */}
              <section className="rounded-2xl border border-[#e2e8f0] bg-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
                <div className="flex items-center justify-between mb-5">
                  <div className="flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-[#635BFF]" />
                    <h2 className="text-sm font-bold text-[#1e1b4b]">
                      Store Workflow Progress
                    </h2>
                  </div>
                  <span className="text-[11px] font-medium text-[#64748b]">
                    Source: {state.weather.source === "open-meteo" ? "Live Open-Meteo" : "Scenario Config"}
                  </span>
                </div>

                <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-4">
                  {[
                    {
                      step: "1. Sense",
                      desc: "Check demand",
                      icon: <ShoppingCart className="w-5 h-5 text-[#2563eb]" />,
                      circleBg: "bg-[#dbeafe]",
                      done: true,
                    },
                    {
                      step: "2. Agents",
                      desc: "Plan purchases",
                      icon: <Bot className="w-5 h-5 text-[#059669]" />,
                      circleBg: "bg-[#d1fae5]",
                      done: true,
                    },
                    {
                      step: "3. Guardrail Gate",
                      desc: "Check budget",
                      icon: <ShieldCheck className="w-5 h-5 text-[#d97706]" />,
                      circleBg: "bg-[#fef3c7]",
                      done: true,
                    },
                    {
                      step: "4. Execution",
                      desc: "Place orders",
                      icon: <Settings className="w-5 h-5 text-[#6d28d9]" />,
                      circleBg: "bg-[#ede9fe]",
                      done: pendingApprovals.length === 0 && autoCount > 0,
                      inProgress: pendingApprovals.length > 0,
                    },
                    {
                      step: "5. Sales & Ledger",
                      desc: "Update records",
                      icon: <BarChart3 className="w-5 h-5 text-[#475569]" />,
                      circleBg: "bg-[#f1f5f9]",
                      done: invoices.length > 0 || state.clock.tick > 0,
                    },
                  ].map((stage, idx, arr) => (
                    <div key={stage.step} className="flex items-center flex-1 gap-3">
                      <div className="flex items-center gap-3">
                        <div className="relative shrink-0">
                          <div className={`w-11 h-11 rounded-full ${stage.circleBg} flex items-center justify-center`}>
                            {stage.icon}
                          </div>
                          {stage.done && (
                            <span className="absolute -top-0.5 -right-0.5 w-4 h-4 rounded-full bg-[#22c55e] text-white flex items-center justify-center border-2 border-white">
                              <Check className="w-2.5 h-2.5 stroke-[3]" />
                            </span>
                          )}
                        </div>
                        <div className="leading-tight">
                          <div className="text-xs font-bold text-[#0f172a] whitespace-nowrap">
                            {stage.step}
                          </div>
                          <div className="text-[11px] text-[#64748b] whitespace-nowrap">
                            {stage.desc}
                          </div>
                          {stage.inProgress && (
                            <span className="inline-block mt-1 px-2 py-0.5 text-[10px] font-semibold rounded-full bg-[#ede9fe] text-[#6d28d9]">
                              In Progress
                            </span>
                          )}
                        </div>
                      </div>

                      {idx < arr.length - 1 && (
                        <ArrowRight className="w-4 h-4 text-[#94a3b8] shrink-0 hidden md:block ml-auto" />
                      )}
                    </div>
                  ))}
                </div>
              </section>

              <AgentWorkflow
                state={state}
                auditLogs={audit_logs}
                approvals={approvals}
              />

             

              {/* SKU Table & Approval Queue */}
              <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <div className="lg:col-span-2 rounded-xl border border-[#e2e8f0] bg-[#ffffff] overflow-hidden">
                  <div className="px-5 py-3.5 border-b border-[#e2e8f0] flex items-center justify-between">
                    <h2 className="font-semibold text-sm text-[#0f172a]">Live SKU Pricing & Inventory</h2>
                    <span className="text-xs text-[#64748b]">
                      Cash: {formatMoney(state.ledger.cash, currency)}
                    </span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm text-left">
                      <thead className="bg-[#f1f5f9] text-xs uppercase text-[#64748b]">
                        <tr>
                          <th className="px-4 py-3 font-medium">SKU</th>
                          <th className="px-4 py-3 font-medium">Stock</th>
                          <th className="px-4 py-3 font-medium">Cost</th>
                          <th className="px-4 py-3 font-medium">Price</th>
                          <th className="px-4 py-3 font-medium">MRP</th>
                          <th className="px-4 py-3 font-medium">Verdict</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#f1f5f9]">
                        {state.skus.map((sku) => (
                          <tr key={sku.sku_id} className="hover:bg-[#f4f6fa]">
                            <td className="px-4 py-3">
                              <div className="font-medium text-[#0f172a]">{sku.name}</div>
                              <div className="text-xs text-[#64748b]">{sku.last_action}</div>
                            </td>
                            <td className="px-4 py-3 font-mono text-[#1e293b]">
                              {sku.current_inventory} / {sku.storage_capacity}
                            </td>
                            <td className="px-4 py-3 font-mono text-[#475569]">
                              {sku.unit_cost.toFixed(2)}
                            </td>
                            <td className="px-4 py-3 font-mono text-[#0f172a] font-medium">
                              {sku.current_price.toFixed(2)}
                            </td>
                            <td className="px-4 py-3 font-mono text-[#64748b]">
                              {sku.mrp != null ? sku.mrp.toFixed(2) : "—"}
                            </td>
                            <td className="px-4 py-3">
                              <span
                                className={`text-[11px] px-2.5 py-0.5 rounded-full font-medium uppercase ${verdictBadgeClass(
                                  sku.last_verdict
                                )}`}
                              >
                                {sku.last_verdict.replace("_", " ")}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] flex flex-col">
                  <div className="px-5 py-3.5 border-b border-[#e2e8f0] flex items-center justify-between">
                    <h2 className="font-semibold text-sm text-[#0f172a]">Owner Approval Queue</h2>
                    <span className="text-xs text-[#e06d53] font-medium">
                      {pendingApprovals.length} pending
                    </span>
                  </div>
                  <div className="p-4 space-y-3 overflow-y-auto max-h-96 flex-1">
                    {pendingApprovals.length === 0 ? (
                      <p className="text-xs text-[#64748b] py-8 text-center">
                        No actions awaiting approval right now.
                      </p>
                    ) : (
                      pendingApprovals.map((item) => (
                        <div
                          key={item.id}
                          className="rounded-lg border border-[#fed7cc] bg-[#fff6f2] p-3 space-y-2"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-semibold text-[#e06d53] uppercase">
                              {item.action_type.replace("_", " ")} · {item.sku_id}
                            </span>
                            <span className="text-xs text-[#94a3b8]">Tick {item.tick}</span>
                          </div>
                          {item.action_type === "price_change" &&
                            item.payload.current_price != null &&
                            item.payload.proposed_price != null && (() => {
                              const oldP = Number(item.payload.current_price);
                              const newP = Number(item.payload.proposed_price);
                              const pct = oldP > 0 ? ((newP - oldP) / oldP) * 100 : 0;
                              const sign = pct >= 0 ? "+" : "";
                              return (
                                <div className="text-xs font-mono font-semibold text-[#0f172a] bg-white/80 border border-[#fed7cc] rounded px-2 py-1">
                                  {formatMoney(oldP, currency)} → {formatMoney(newP, currency)} ({sign}{pct.toFixed(1)}%)
                                </div>
                              );
                            })()}
                          <p className="text-xs text-[#334155]">
                            {item.reasons.map((r) => r.message).join(" ")}
                          </p>
                          <div className="flex gap-2 pt-1">
                            <button
                              disabled={busy}
                              onClick={() => handleDecision(item.id, "approve")}
                              className="flex-1 rounded-md bg-[#1e293b] hover:bg-[#0f172a] text-xs font-medium py-1.5 text-white"
                            >
                              Approve
                            </button>
                            <button
                              disabled={busy}
                              onClick={() => handleDecision(item.id, "reject")}
                              className="flex-1 rounded-md bg-[#e11d48] hover:bg-[#be123c] text-xs font-medium py-1.5 text-white"
                            >
                              Reject
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </section>

              {/* Chart & Audit Feed */}
              <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] p-5">
                  <h2 className="font-semibold text-sm text-[#0f172a] mb-4">Revenue & Profit Trend</h2>
                  {state.ledger.history.length === 0 ? (
                    <div className="h-60 flex items-center justify-center text-xs text-[#64748b]">
                      Click "Run Next Tick" to generate trend data.
                    </div>
                  ) : (
                    <div className="h-60">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={state.ledger.history}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                          <XAxis dataKey="tick" stroke="#64748b" fontSize={12} />
                          <YAxis stroke="#64748b" fontSize={12} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "#ffffff",
                              border: "1px solid #e2e8f0",
                              borderRadius: "8px",
                            }}
                          />
                          <Legend />
                          <Line type="monotone" dataKey="revenue" name="Revenue" stroke="#6d8196" strokeWidth={2.5} />
                          <Line type="monotone" dataKey="profit" name="Profit" stroke="#4a7a5c" strokeWidth={2.5} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </div>

                <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] flex flex-col">
                  <div className="px-5 py-3.5 border-b border-[#e2e8f0]">
                    <h2 className="font-semibold text-sm text-[#0f172a]">Decision Audit Feed</h2>
                  </div>
                  <div className="p-4 space-y-2.5 overflow-y-auto max-h-64 flex-1">
                    {audit_logs.length === 0 ? (
                      <p className="text-xs text-[#64748b] py-8 text-center">No decisions logged yet.</p>
                    ) : (
                      audit_logs.map((log) => (
                        <div key={log.id} className="text-xs border-b border-[#f1f5f9] pb-2 last:border-b-0">
                          <div className="flex items-center justify-between mb-0.5">
                            <span className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${verdictBadgeClass(log.verdict)}`}>
                              {log.verdict}
                            </span>
                            <span className="text-[#94a3b8]">
                              Tick {log.tick} · {log.category} · {log.sku_id}
                            </span>
                          </div>
                          <p className="text-[#334155] leading-relaxed">{log.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </section>
            </>
          )}

          {/* ==================== POS BILLING TAB ==================== */}
          {activeTab === "billing" && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 rounded-xl border border-[#e2e8f0] bg-[#ffffff] p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h2 className="font-semibold text-sm text-[#0f172a]">POS Checkout — Select Items</h2>
                  <input
                    type="text"
                    value={billingSearch}
                    onChange={(e) => setBillingSearch(e.target.value)}
                    placeholder="Search item or SKU..."
                    className="rounded-lg border border-[#e2e8f0] bg-white px-3 py-1.5 text-xs w-56"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {state.skus
                    .filter(
                      (s) =>
                        !billingSearch.trim() ||
                        s.name.toLowerCase().includes(billingSearch.toLowerCase()) ||
                        s.sku_id.toLowerCase().includes(billingSearch.toLowerCase())
                    )
                    .map((sku) => {
                      const inCart = cart[sku.sku_id] || 0;
                      return (
                        <div
                          key={sku.sku_id}
                          className="rounded-lg border border-[#e2e8f0] bg-[#f8fafc] p-3 flex items-center justify-between"
                        >
                          <div>
                            <div className="text-sm font-medium text-[#0f172a]">{sku.name}</div>
                            <div className="text-xs text-[#64748b]">
                              {formatMoney(sku.current_price, currency)} · Stock: {sku.current_inventory}
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <button
                              onClick={() => updateCartQty(sku.sku_id, -1, sku.current_inventory)}
                              disabled={inCart === 0}
                              className="w-7 h-7 rounded bg-[#e2e8f0] text-[#0f172a] disabled:opacity-40"
                            >
                              −
                            </button>
                            <span className="w-6 text-center text-sm font-mono">{inCart}</span>
                            <button
                              onClick={() => updateCartQty(sku.sku_id, 1, sku.current_inventory)}
                              disabled={inCart >= sku.current_inventory}
                              className="w-7 h-7 rounded bg-[#1e293b] text-white disabled:bg-[#cbd5e1]"
                            >
                              +
                            </button>
                          </div>
                        </div>
                      );
                    })}
                </div>
              </div>

              <div className="space-y-6">
                <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] p-5 space-y-4">
                  <h2 className="font-semibold text-sm text-[#0f172a]">Current Bill</h2>
                  {cartLines.length === 0 ? (
                    <p className="text-xs text-[#64748b] py-6 text-center">Add items to start a bill.</p>
                  ) : (
                    <div className="space-y-2 text-xs">
                      {cartLines.map(({ sku, qty, subtotal }) => (
                        <div key={sku.sku_id} className="flex justify-between border-b border-[#f1f5f9] pb-1.5">
                          <span>
                            {sku.name} × {qty}
                          </span>
                          <span className="font-mono">{subtotal.toFixed(2)}</span>
                        </div>
                      ))}
                      <div className="flex justify-between font-semibold text-sm pt-2 text-[#0f172a]">
                        <span>Total</span>
                        <span>{formatMoney(cartTotal, currency)}</span>
                      </div>
                    </div>
                  )}
                  <input
                    type="text"
                    value={customerNote}
                    onChange={(e) => setCustomerNote(e.target.value)}
                    placeholder="Optional customer note / phone"
                    className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-xs"
                  />
                  <button
                    disabled={busy || cartLines.length === 0}
                    onClick={handleCheckout}
                    className="w-full rounded-lg bg-[#1e293b] hover:bg-[#0f172a] disabled:bg-[#cbd5e1] py-2.5 text-sm font-medium text-white"
                  >
                    Complete Sale
                  </button>
                </div>

                <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] p-5">
                  <h2 className="font-semibold text-sm text-[#0f172a] mb-3">Recent Invoices</h2>
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {invoices.length === 0 ? (
                      <p className="text-xs text-[#64748b]">No bills recorded yet.</p>
                    ) : (
                      invoices.map((inv) => (
                        <div key={inv.id} className="text-xs border-b border-[#f1f5f9] pb-2">
                          <div className="flex justify-between font-medium text-[#0f172a]">
                            <span>{inv.invoice_number}</span>
                            <span>{formatMoney(inv.total_revenue, currency)}</span>
                          </div>
                          <div className="text-[#64748b]">
                            {inv.item_count} item(s) · Profit: {formatMoney(inv.total_profit, currency)}
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ==================== ALL ITEMS TAB ==================== */}
          {activeTab === "catalog" && (
            <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] overflow-hidden">
              <div className="p-4 border-b border-[#e2e8f0] flex flex-wrap gap-3 items-center justify-between">
                <h2 className="font-semibold text-sm text-[#0f172a]">
                  All Items ({filteredCatalog.length})
                </h2>
                <div className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    value={catalogSearch}
                    onChange={(e) => setCatalogSearch(e.target.value)}
                    placeholder="Search name or SKU..."
                    className="rounded-lg border border-[#e2e8f0] bg-white px-3 py-1.5 text-xs"
                  />
                  <select
                    value={categoryFilter}
                    onChange={(e) => setCategoryFilter(e.target.value)}
                    className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 text-xs"
                  >
                    {categories.map((c) => (
                      <option key={c} value={c}>
                        {c === "all" ? "All Categories" : c}
                      </option>
                    ))}
                  </select>
                  <select
                    value={stockFilter}
                    onChange={(e) => setStockFilter(e.target.value as typeof stockFilter)}
                    className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 text-xs"
                  >
                    <option value="all">All Stock</option>
                    <option value="low">Low Stock</option>
                    <option value="expiry">Near Expiry</option>
                    <option value="out">Out of Stock</option>
                  </select>
                </div>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm text-left">
                  <thead className="bg-[#f1f5f9] text-xs uppercase text-[#64748b]">
                    <tr>
                      <th className="px-4 py-3 font-medium">SKU / Name</th>
                      <th className="px-4 py-3 font-medium">Category</th>
                      <th className="px-4 py-3 font-medium">Stock</th>
                      <th className="px-4 py-3 font-medium">Cost</th>
                      <th className="px-4 py-3 font-medium">Selling Price</th>
                      <th className="px-4 py-3 font-medium">Legal MRP</th>
                      <th className="px-4 py-3 font-medium">Expiry</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#f1f5f9]">
                    {filteredCatalog.map((sku) => (
                      <tr key={sku.sku_id} className="hover:bg-[#f4f6fa]">
                        <td className="px-4 py-3">
                          <div className="font-medium text-[#0f172a]">{sku.name}</div>
                          <div className="text-xs text-[#64748b] font-mono">{sku.sku_id}</div>
                        </td>
                        <td className="px-4 py-3 text-xs text-[#475569]">{sku.category}</td>
                        <td className="px-4 py-3 font-mono text-[#1e293b]">
                          {sku.current_inventory} / {sku.storage_capacity}
                        </td>
                        <td className="px-4 py-3 font-mono text-[#475569]">{sku.unit_cost.toFixed(2)}</td>
                        <td className="px-4 py-3 font-mono font-medium text-[#0f172a]">
                          {sku.current_price.toFixed(2)}
                        </td>
                        <td className="px-4 py-3 font-mono text-[#64748b]">
                          {sku.mrp != null ? sku.mrp.toFixed(2) : "—"}
                        </td>
                        <td className="px-4 py-3 text-xs text-[#475569]">
                          {sku.days_to_expiry != null ? `${sku.days_to_expiry}d` : "Non-perishable"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ==================== OWNER SETTINGS TAB ==================== */}
          {activeTab === "settings" && user.role === "owner" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Add/Update Product + CSV Import */}
              <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="font-semibold text-sm text-[#0f172a]">Add / Update Product</h2>
                  <label className="cursor-pointer rounded-lg bg-[#e2e8f0] hover:bg-[#cbd5e1] px-3 py-1.5 text-xs font-medium text-[#0f172a]">
                    Import CSV
                    <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
                  </label>
                </div>
                <form onSubmit={handleAddProduct} className="grid grid-cols-2 gap-3 text-xs">
                  <input required placeholder="SKU ID (e.g. ginger_tea)" value={newSku.sku_id} onChange={(e) => setNewSku({ ...newSku, sku_id: e.target.value })} className="rounded border border-[#e2e8f0] px-2.5 py-2" />
                  <input required placeholder="Product Name" value={newSku.name} onChange={(e) => setNewSku({ ...newSku, name: e.target.value })} className="rounded border border-[#e2e8f0] px-2.5 py-2" />
                  <input required placeholder="Category" value={newSku.category} onChange={(e) => setNewSku({ ...newSku, category: e.target.value })} className="rounded border border-[#e2e8f0] px-2.5 py-2" />
                  <input required type="number" step="0.01" placeholder="Unit Cost" value={newSku.unit_cost} onChange={(e) => setNewSku({ ...newSku, unit_cost: e.target.value })} className="rounded border border-[#e2e8f0] px-2.5 py-2" />
                  <input required type="number" step="0.01" placeholder="Selling Price" value={newSku.current_price} onChange={(e) => setNewSku({ ...newSku, current_price: e.target.value })} className="rounded border border-[#e2e8f0] px-2.5 py-2" />
                  <input type="number" step="0.01" placeholder="Legal MRP (optional)" value={newSku.mrp} onChange={(e) => setNewSku({ ...newSku, mrp: e.target.value })} className="rounded border border-[#e2e8f0] px-2.5 py-2" />
                  <input required type="number" placeholder="Current Stock" value={newSku.current_inventory} onChange={(e) => setNewSku({ ...newSku, current_inventory: e.target.value })} className="rounded border border-[#e2e8f0] px-2.5 py-2" />
                  <input required type="number" placeholder="Storage Capacity" value={newSku.storage_capacity} onChange={(e) => setNewSku({ ...newSku, storage_capacity: e.target.value })} className="rounded border border-[#e2e8f0] px-2.5 py-2" />
                  <button type="submit" disabled={busy} className="col-span-2 rounded-lg bg-[#1e293b] hover:bg-[#0f172a] py-2 text-xs font-medium text-white">
                    Save Product
                  </button>
                </form>
              </div>

              {/* Store Location & Guardrail Limits */}
              {settings && (
                <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] p-5 space-y-4">
                  <h2 className="font-semibold text-sm text-[#0f172a]">Store Location & Guardrail Limits</h2>
                  <form onSubmit={handleSaveSettings} className="grid grid-cols-2 gap-3 text-xs">
                    <div className="col-span-2">
                      <label className="block text-[#64748b] mb-1">Store Name</label>
                      <input value={settings.store_name} onChange={(e) => setSettings({ ...settings, store_name: e.target.value })} className="w-full rounded border border-[#e2e8f0] px-2.5 py-2" />
                    </div>
                    <div>
                      <label className="block text-[#64748b] mb-1">Latitude (Weather)</label>
                      <input type="number" step="0.0001" value={settings.latitude} onChange={(e) => setSettings({ ...settings, latitude: Number(e.target.value) })} className="w-full rounded border border-[#e2e8f0] px-2.5 py-2" />
                    </div>
                    <div>
                      <label className="block text-[#64748b] mb-1">Longitude (Weather)</label>
                      <input type="number" step="0.0001" value={settings.longitude} onChange={(e) => setSettings({ ...settings, longitude: Number(e.target.value) })} className="w-full rounded border border-[#e2e8f0] px-2.5 py-2" />
                    </div>
                    <div>
                      <label className="block text-[#64748b] mb-1">Min Margin %</label>
                      <input type="number" step="0.1" value={settings.min_margin_pct} onChange={(e) => setSettings({ ...settings, min_margin_pct: Number(e.target.value) })} className="w-full rounded border border-[#e2e8f0] px-2.5 py-2" />
                    </div>
                    <div>
                      <label className="block text-[#64748b] mb-1">Auto Price Swing %</label>
                      <input type="number" step="0.1" value={settings.max_auto_price_swing_pct} onChange={(e) => setSettings({ ...settings, max_auto_price_swing_pct: Number(e.target.value) })} className="w-full rounded border border-[#e2e8f0] px-2.5 py-2" />
                    </div>
                    <div>
                      <label className="block text-[#64748b] mb-1">Hard Increase Cap %</label>
                      <input type="number" step="0.1" value={settings.max_price_increase_hard_cap_pct} onChange={(e) => setSettings({ ...settings, max_price_increase_hard_cap_pct: Number(e.target.value) })} className="w-full rounded border border-[#e2e8f0] px-2.5 py-2" />
                    </div>
                    <div>
                      <label className="block text-[#64748b] mb-1">Auto PO Budget Cap</label>
                      <input type="number" step="100" value={settings.auto_po_budget_cap} onChange={(e) => setSettings({ ...settings, auto_po_budget_cap: Number(e.target.value) })} className="w-full rounded border border-[#e2e8f0] px-2.5 py-2" />
                    </div>
                    <button type="submit" disabled={busy} className="col-span-2 rounded-lg bg-[#1e293b] hover:bg-[#0f172a] py-2 text-xs font-medium text-white">
                      Save Settings & Guardrails
                    </button>
                  </form>
                </div>
              )}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}