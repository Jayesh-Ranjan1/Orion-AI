import { Menu, Plus, Save, UserRound } from "lucide-react";

import OmLogo from "../OmLogo/OmLogo";
import ProviderSelector from "../ProviderSelector/ProviderSelector";
import StatusBadge from "../StatusBadge/StatusBadge";
import type { ProviderState } from "../../types/mission";

type HeaderProps = {
  admin: boolean;
  onAccount: () => void;
  providerState: ProviderState;
  selectedProvider: ProviderState;
  onOpenDrawer: () => void;
  onSelectProvider: (provider: ProviderState) => void;
  onSave: () => void;
  onNew: () => void;
  canSave: boolean;
  busy: boolean;
};

export default function Header({ admin, onAccount, providerState, selectedProvider, onOpenDrawer, onSelectProvider, onSave, onNew, canSave, busy }: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-white/10 bg-[#080914]/58 px-4 py-3 backdrop-blur-2xl sm:px-6">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onOpenDrawer}
            className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl border border-white/10 bg-white/[0.055] text-zinc-100 shadow-lg transition hover:border-[#F5C46A]/35 hover:text-[#F5C46A] focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/50"
            aria-label="Open Orion navigation"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>

          <div className="flex min-w-0 items-center gap-3">
            <OmLogo size="sm" className="h-9 w-9 sm:h-10 sm:w-10" />
            <div className="min-w-0">
              <h1 className="truncate text-sm font-semibold uppercase tracking-[0.32em] text-[#F5C46A] sm:text-base">Orion</h1>
              <p className="hidden text-[0.66rem] uppercase tracking-[0.22em] text-zinc-500 sm:block">THE AI OPERATING SYSTEM</p>
            </div>
          </div>
        </div>

        <div className="flex min-w-0 items-center justify-end gap-2 sm:gap-3">
          {admin ? <><div className="hidden sm:block">
            <ProviderSelector activeProvider={providerState} selectedProvider={selectedProvider} onSelectProvider={onSelectProvider} />
          </div>
          <div className="hidden md:block">
            <StatusBadge providerState={providerState} />
          </div></> : <span className="hidden text-xs text-zinc-300 sm:inline">Automatic · Local</span>}
          <button type="button" aria-label="New conversation" title="New conversation" onClick={onNew} disabled={busy}
            className="grid h-10 w-10 shrink-0 place-items-center rounded-lg border border-white/10 disabled:opacity-40">
            <Plus className="h-4 w-4" aria-hidden="true" />
          </button>
          <button type="button" aria-label="Save to Memory" title="Save to Memory" onClick={onSave} disabled={!canSave || busy}
            className="flex h-10 shrink-0 items-center gap-2 rounded-lg border border-[#F5C46A]/35 px-3 text-sm text-[#F5C46A] disabled:opacity-40">
            <Save className="h-4 w-4" aria-hidden="true" /><span className="hidden lg:inline">Save to Memory</span>
          </button>
          <button
            type="button"
            className="grid h-11 w-11 shrink-0 place-items-center rounded-2xl border border-white/10 bg-white/[0.055] text-zinc-100 shadow-lg transition hover:border-white/20 focus:outline-none focus:ring-2 focus:ring-[#F5C46A]/50"
            onClick={onAccount} aria-label={admin ? "Sign out" : "Administrator sign in"} title={admin ? "Sign out" : "Administrator sign in"}
          >
            <UserRound className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </div>
      {admin && <div className="mx-auto mt-3 block max-w-sm sm:hidden">
        <ProviderSelector activeProvider={providerState} selectedProvider={selectedProvider} onSelectProvider={onSelectProvider} />
      </div>}
    </header>
  );
}
