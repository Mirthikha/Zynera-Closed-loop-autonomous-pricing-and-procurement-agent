import { type ApprovalItem, type AuditLogItem, type SimState } from "../api";

interface AgentWorkflowProps {
  state: SimState;
  auditLogs: AuditLogItem[];
  approvals: ApprovalItem[];
}

function verdictPill(verdict: string) {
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

export default function AgentWorkflow({
  state,
  auditLogs,
  approvals,
}: AgentWorkflowProps) {
  const latestTick = state.clock.tick;
  const tickLogs = auditLogs.filter((l) => l.tick === latestTick);

  const poLogs = tickLogs.filter((l) => l.category === "procurement");
  const priceLogs = tickLogs.filter((l) => l.category === "pricing");

  const pendingPo = approvals.filter(
    (a) => a.status === "pending" && a.action_type === "purchase_order"
  ).length;
  const pendingPrice = approvals.filter(
    (a) => a.status === "pending" && a.action_type === "price_change"
  ).length;

  const poAuto = poLogs.filter((l) => l.verdict === "auto").length;
  const poBlock = poLogs.filter((l) => l.verdict === "block").length;

  const priceAuto = priceLogs.filter((l) => l.verdict === "auto").length;
  const priceBlock = priceLogs.filter((l) => l.verdict === "block").length;

  return (
    <section className="space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <h2 className="text-sm font-semibold text-[#0f172a]">
            Live Dual-Agent Workflow — Tick {latestTick}
          </h2>
          <p className="text-xs text-[#64748b]">
            Real-time trace of how both autonomous agents sense, decide, and pass the Guardrail Gate.
          </p>
        </div>
        <span className="text-[11px] px-2.5 py-1 rounded-full bg-[#f1f5f9] text-[#475569] border border-[#e2e8f0]">
          Weather Source:{" "}
          {state.weather.source === "open-meteo" ? "Live Open-Meteo" : "Scenario Config"}
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* ================= PROCUREMENT AGENT ================= */}
        <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] overflow-hidden shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
          <div className="px-4 py-3 border-b border-[#e2e8f0] bg-[#f1f5f9] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-[#1e293b]" />
              <h3 className="text-sm font-semibold text-[#0f172a]">
                Procurement Agent
              </h3>
            </div>
            <span className="text-[11px] font-medium text-[#475569]">
              {poLogs.length} decision(s)
            </span>
          </div>

          {/* Mini pipeline */}
          <div className="px-4 pt-3 pb-2 grid grid-cols-3 gap-2 text-[11px]">
            <div className="rounded-lg border border-[#e2e8f0] bg-[#f8fafc] p-2">
              <div className="font-semibold text-[#0f172a]">1. Check Stock</div>
              <div className="text-[#64748b] mt-0.5">
                {state.skus.length} SKUs · {state.weather.condition} (
                {state.weather.multiplier.toFixed(2)}x)
              </div>
            </div>
            <div className="rounded-lg border border-[#a7f3d0] bg-[#ecfdf5] p-2">
              <div className="font-semibold text-[#0f172a]">2. Pick Supplier</div>
              <div className="text-[#065f46] mt-0.5">
                Trusted first → Backup if OOS
              </div>
            </div>
            <div className="rounded-lg border border-[#fed7cc] bg-[#fff6f2] p-2">
              <div className="font-semibold text-[#0f172a]">3. Gate</div>
              <div className="text-[#c2410c] mt-0.5">
                {poAuto} auto · {pendingPo} ask · {poBlock} block
              </div>
            </div>
          </div>

          {/* Decisions list */}
          <div className="p-4 pt-2 space-y-2 max-h-64 overflow-y-auto">
            {poLogs.length === 0 ? (
              <p className="text-xs text-[#64748b] py-5 text-center border border-dashed border-[#e2e8f0] rounded-lg">
                No purchase orders triggered in Tick {latestTick}. Click{" "}
                <span className="font-medium">Run Next Tick</span> to execute.
              </p>
            ) : (
              poLogs.map((log) => (
                <div
                  key={log.id}
                  className="rounded-lg border border-[#e2e8f0] bg-[#f8fafc] p-3 space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#0f172a] uppercase">
                      {log.sku_id}
                    </span>
                    <span
                      className={`text-[10px] px-2 py-0.5 rounded-full font-semibold uppercase ${verdictPill(
                        log.verdict
                      )}`}
                    >
                      {log.verdict.replace("_", " ")}
                    </span>
                  </div>
                  <p className="text-xs text-[#334155] leading-relaxed">
                    {log.message}
                  </p>
                </div>
              ))
            )}
          </div>
        </div>

        {/* ================= PRICING AGENT ================= */}
        <div className="rounded-xl border border-[#e2e8f0] bg-[#ffffff] overflow-hidden shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
          <div className="px-4 py-3 border-b border-[#e2e8f0] bg-[#f1f5f9] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-full bg-[#e06d53]" />
              <h3 className="text-sm font-semibold text-[#0f172a]">
                Pricing Agent
              </h3>
            </div>
            <span className="text-[11px] font-medium text-[#475569]">
              {priceLogs.length} decision(s)
            </span>
          </div>

          {/* Mini pipeline */}
          <div className="px-4 pt-3 pb-2 grid grid-cols-3 gap-2 text-[11px]">
            <div className="rounded-lg border border-[#e2e8f0] bg-[#f8fafc] p-2">
              <div className="font-semibold text-[#0f172a]">1. Cost & Expiry</div>
              <div className="text-[#64748b] mt-0.5">
                Reads unit cost, margin & shelf life
              </div>
            </div>
            <div className="rounded-lg border border-[#a7f3d0] bg-[#ecfdf5] p-2">
              <div className="font-semibold text-[#0f172a]">2. Reprice</div>
              <div className="text-[#065f46] mt-0.5">
                Proposes price ≤ Legal MRP
              </div>
            </div>
            <div className="rounded-lg border border-[#fed7cc] bg-[#fff6f2] p-2">
              <div className="font-semibold text-[#0f172a]">3. Gate</div>
              <div className="text-[#c2410c] mt-0.5">
                {priceAuto} auto · {pendingPrice} ask · {priceBlock} block
              </div>
            </div>
          </div>

          {/* Decisions list */}
          <div className="p-4 pt-2 space-y-2 max-h-64 overflow-y-auto">
            {priceLogs.length === 0 ? (
              <p className="text-xs text-[#64748b] py-5 text-center border border-dashed border-[#e2e8f0] rounded-lg">
                No price changes triggered in Tick {latestTick}. Click{" "}
                <span className="font-medium">Run Next Tick</span> to execute.
              </p>
            ) : (
              priceLogs.map((log) => (
                <div
                  key={log.id}
                  className="rounded-lg border border-[#e2e8f0] bg-[#f8fafc] p-3 space-y-1"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#0f172a] uppercase">
                      {log.sku_id}
                    </span>
                    <span
                      className={`text-[10px] px-2 py-0.5 rounded-full font-semibold uppercase ${verdictPill(
                        log.verdict
                      )}`}
                    >
                      {log.verdict.replace("_", " ")}
                    </span>
                  </div>
                  <p className="text-xs text-[#334155] leading-relaxed">
                    {log.message}
                  </p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </section>
  );
}