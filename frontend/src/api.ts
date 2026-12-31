export interface SkuState {
  sku_id: string;
  name: string;
  category: string;
  base_unit_cost: number;
  unit_cost: number;
  current_price: number;
  mrp?: number | null;
  base_daily_velocity: number;
  current_inventory: number;
  storage_capacity: number;
  safety_stock: number;
  shelf_life_days: number | null;
  days_to_expiry: number | null;
  last_verdict: string;
  last_action: string;
}

export interface TickSummary {
  tick: number;
  revenue: number;
  cogs: number;
  profit: number;
  stockouts: number;
  ending_cash: number;
  total_inventory: number;
  events: string[];
}

export interface SimState {
  store: {
    store_id: string;
    name: string;
    currency: string;
    starting_cash: number;
    target_margin_pct: number;
    latitude?: number;
    longitude?: number;
  };
  scenario: {
    scenario_id: string;
    name: string;
    description: string;
    total_ticks: number;
  };
  clock: { tick: number; total_ticks: number };
  ledger: {
    cash: number;
    total_revenue: number;
    total_cogs: number;
    total_po_spend: number;
    total_stockouts: number;
    history: TickSummary[];
  };
  weather: {
    tick: number;
    condition: string;
    multiplier: number;
    temperature_c?: number | null;
    source?: string;
  };
  skus: SkuState[];
  last_events: string[];
}

export interface ApprovalItem {
  id: number;
  tick: number;
  action_type: "price_change" | "purchase_order";
  sku_id: string;
  payload: Record<string, unknown>;
  reasons: { code: string; verdict: string; message: string }[];
  status: "pending" | "approved" | "rejected";
}

export interface AuditLogItem {
  id: number;
  tick: number;
  category: string;
  sku_id: string;
  verdict: string;
  message: string;
  details: Record<string, unknown>;
}

export interface InvoiceItemLine {
  sku_id: string;
  sku_name: string;
  quantity: number;
  unit_price: number;
  unit_cost: number;
  line_revenue: number;
  line_cogs: number;
}

export interface InvoiceRecord {
  id: number;
  invoice_number: string;
  total_revenue: number;
  total_cogs: number;
  total_profit: number;
  item_count: number;
  customer_note: string;
  created_at?: string;
  items: InvoiceItemLine[];
}

export interface OwnerSettings {
  store_name: string;
  latitude: number;
  longitude: number;
  min_margin_pct: number;
  max_auto_price_swing_pct: number;
  max_price_increase_hard_cap_pct: number;
  clearance_min_price_pct_of_cost: number;
  auto_po_budget_cap: number;
}

export interface DashboardPayload {
  state: SimState;
  approvals: ApprovalItem[];
  audit_logs: AuditLogItem[];
  invoices?: InvoiceRecord[];
}

export async function fetchDashboard(): Promise<DashboardPayload> {
  const res = await fetch("/api/state");
  if (!res.ok) throw new Error("Failed to fetch simulation state");
  return res.json();
}

export async function resetSim(scenarioId: string): Promise<DashboardPayload> {
  const res = await fetch("/api/sim/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ scenario_id: scenarioId }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to reset simulation" }));
    throw new Error(err.detail || "Failed to reset simulation");
  }
  return res.json();
}

export async function stepSim(): Promise<DashboardPayload> {
  const res = await fetch("/api/sim/step", { method: "POST" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to run next tick" }));
    throw new Error(err.detail || "Failed to run next tick");
  }
  return res.json();
}

export async function decideApproval(
  id: number,
  decision: "approve" | "reject"
): Promise<DashboardPayload> {
  const res = await fetch(`/api/approvals/${id}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision }),
  });
  if (!res.ok) throw new Error("Failed to resolve approval");
  return res.json();
}

export async function fetchInvoices(): Promise<{ invoices: InvoiceRecord[] }> {
  const res = await fetch("/api/invoices");
  if (!res.ok) throw new Error("Failed to fetch invoices");
  return res.json();
}

export async function checkoutCart(
  items: { sku_id: string; quantity: number }[],
  customer_note = ""
): Promise<DashboardPayload & { invoice: InvoiceRecord; invoices: InvoiceRecord[] }> {
  const res = await fetch("/api/billing/checkout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ items, customer_note }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Checkout failed" }));
    throw new Error(err.detail || "Checkout failed");
  }
  return res.json();
}

export async function upsertProduct(product: {
  sku_id: string;
  name: string;
  category: string;
  unit_cost: number;
  current_price: number;
  mrp: number | null;
  base_daily_velocity: number;
  current_inventory: number;
  storage_capacity: number;
  safety_stock: number;
  shelf_life_days: number | null;
  days_to_expiry: number | null;
}): Promise<{ state: SimState; audit_logs: AuditLogItem[] }> {
  const res = await fetch("/api/products", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(product),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Save failed" }));
    throw new Error(err.detail || "Save failed");
  }
  return res.json();
}

export async function importProductsCsv(file: File): Promise<{
  imported_count: number;
  state: SimState;
  audit_logs: AuditLogItem[];
}> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch("/api/products/import-csv", {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "CSV import failed" }));
    throw new Error(err.detail || "CSV import failed");
  }
  return res.json();
}

export async function fetchOwnerSettings(): Promise<{ settings: OwnerSettings }> {
  const res = await fetch("/api/settings");
  if (!res.ok) throw new Error("Failed to load settings");
  return res.json();
}

export async function saveOwnerSettings(
  settings: OwnerSettings
): Promise<{ settings: OwnerSettings }> {
  const res = await fetch("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(settings),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to save settings" }));
    throw new Error(err.detail || "Failed to save settings");
  }
  return res.json();
}