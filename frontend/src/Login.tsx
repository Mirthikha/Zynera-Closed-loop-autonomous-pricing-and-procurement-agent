import { useState } from "react";

export type UserRole = "owner" | "cashier";

interface LoginProps {
  onLogin: (role: UserRole, name: string) => void;
}

export default function Login({ onLogin }: LoginProps) {
  const [role, setRole] = useState<UserRole>("owner");
  const [name, setName] = useState("Store Owner");

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    onLogin(role, name.trim() || (role === "owner" ? "Store Owner" : "Cashier"));
  }

  return (
    <div className="min-h-screen bg-[#f4f6fa] flex items-center justify-center p-6">
      <div className="w-full max-w-md rounded-2xl border border-[#e2e8f0] bg-[#ffffff] p-8 shadow-sm">
        <div className="mb-6">
          <span className="inline-block text-xs px-2.5 py-0.5 rounded-full bg-[#ecfdf5] text-[#047857] border border-[#a7f3d0] font-medium">
            Retail AI Control Room
          </span>
          <h1 className="text-2xl font-semibold text-[#0f172a] mt-3">Zynera</h1>
          <p className="text-sm text-[#64748b] mt-1">
            Sign in to manage pricing, inventory, POS billing, and owner guardrails.
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-[#475569] mb-1.5">
              Select Role
            </label>
            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => {
                  setRole("owner");
                  setName("Store Owner");
                }}
                className={`rounded-lg border px-3 py-2.5 text-sm font-medium transition ${
                  role === "owner"
                    ? "bg-[#1e293b] text-white border-[#1e293b]"
                    : "bg-white text-[#334155] border-[#e2e8f0] hover:bg-[#f1f5f9]"
                }`}
              >
                Owner
              </button>
              <button
                type="button"
                onClick={() => {
                  setRole("cashier");
                  setName("Cashier Desk");
                }}
                className={`rounded-lg border px-3 py-2.5 text-sm font-medium transition ${
                  role === "cashier"
                    ? "bg-[#1e293b] text-white border-[#1e293b]"
                    : "bg-white text-[#334155] border-[#e2e8f0] hover:bg-[#f1f5f9]"
                }`}
              >
                Cashier / POS
              </button>
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-[#475569] mb-1.5">
              Display Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus:outline-none focus:ring-2 focus:ring-[#6b8e78]/40"
              placeholder="Enter your name"
            />
          </div>

          <button
            type="submit"
            className="w-full rounded-lg bg-[#1e293b] hover:bg-[#0f172a] py-2.5 text-sm font-medium text-white transition"
          >
            Enter {role === "owner" ? "Owner Dashboard" : "POS Billing"}
          </button>
        </form>
      </div>
    </div>
  );
}