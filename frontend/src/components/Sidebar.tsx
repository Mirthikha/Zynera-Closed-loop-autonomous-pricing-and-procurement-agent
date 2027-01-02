import React from "react";
import {
  ShoppingCart,
  Home,
  ReceiptText,
  Package,
  Settings,
  Headphones,
} from "lucide-react";

export type TabId = "dashboard" | "billing" | "catalog" | "settings";

interface SidebarProps {
  activeTab: TabId;
  onSelectTab: (tab: TabId) => void;
  storeName?: string;
  tabs: { id: TabId; label: string }[];
}

const ICONS: Record<TabId, React.ReactNode> = {
  dashboard: <Home className="w-4 h-4" />,
  billing: <ReceiptText className="w-4 h-4" />,
  catalog: <Package className="w-4 h-4" />,
  settings: <Settings className="w-4 h-4" />,
};

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  storeName = "FreshMart",
  tabs,
}) => {
  return (
    <aside className="w-56 bg-[#27235C] text-white flex flex-col justify-between p-4 fixed top-0 left-0 h-screen z-20">
      <div>
        <div className="flex items-center gap-3 px-2 mb-8 mt-1">
          <div className="bg-white/10 p-2 rounded-xl">
            <ShoppingCart className="w-5 h-5 text-white" />
          </div>
          <div className="leading-tight min-w-0">
            <div className="font-bold text-base tracking-tight">Zynera</div>
            <div className="text-xs text-indigo-200 truncate">{storeName}</div>
          </div>
        </div>

        <nav className="space-y-1.5">
          {tabs.map((item) => {
            const isActive = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onSelectTab(item.id)}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors text-left ${
                  isActive
                    ? "bg-[#635BFF] !text-white shadow-sm"
                    : "bg-transparent !text-indigo-100 hover:bg-white/10 hover:!text-white"
                }`}
              >
                {ICONS[item.id]}
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="bg-white/10 rounded-xl p-3.5 text-center border border-white/10">
        <Headphones className="w-4 h-4 text-indigo-200 mx-auto mb-1.5" />
        <p className="text-xs font-medium text-white">Need Help?</p>
        <p className="text-[11px] text-indigo-200 mt-0.5">Contact Support</p>
      </div>
    </aside>
  );
};