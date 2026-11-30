"use client";

import React from "react";

export type ViewId = "overview" | "upload" | "trends" | "whatif" | "handoff";

interface NavItem {
  id: ViewId;
  label: string;
  glyph: string;
}

export const NAV_ITEMS: NavItem[] = [
  { id: "overview", label: "Overview", glyph: "◫" },
  { id: "upload", label: "Upload report", glyph: "↑" },
  { id: "trends", label: "Health trends", glyph: "⌁" },
  { id: "whatif", label: "What-if lab", glyph: "◎" },
  { id: "handoff", label: "Doctor handoff", glyph: "✚" },
];

interface AppShellProps {
  activeView: ViewId;
  onNavigate: (view: ViewId) => void;
  cloudAiOn: boolean;
  userName?: string | null;
  children: React.ReactNode;
}

function initialsOf(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "HS";
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}

function NavButton({
  item,
  active,
  onClick,
  compact = false,
}: {
  item: NavItem;
  active: boolean;
  onClick: () => void;
  compact?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={`flex items-center gap-3 rounded-[9px] text-left text-[13px] font-semibold transition-colors ${
        compact ? "shrink-0 px-3 py-2" : "w-full px-4 py-2.5"
      } ${
        active
          ? "bg-sidebar-active text-white"
          : "text-sidebar-text hover:bg-sidebar-active/60 hover:text-white"
      }`}
    >
      <span
        aria-hidden="true"
        className={`w-[18px] text-center text-[15px] ${
          active ? "text-sidebar-accent" : "text-[#a6c0ba]"
        }`}
      >
        {item.glyph}
      </span>
      {item.label}
    </button>
  );
}

export const AppShell: React.FC<AppShellProps> = ({
  activeView,
  onNavigate,
  cloudAiOn,
  userName,
  children,
}) => {
  const displayName = userName?.trim() || "Personal workspace";
  const initials = userName?.trim() ? initialsOf(userName) : "HS";

  return (
    <div className="min-h-screen bg-surface lg:flex">
      {/* Sidebar (desktop) */}
      <aside className="hidden lg:flex lg:w-[236px] lg:shrink-0 lg:flex-col bg-sidebar text-white sticky top-0 h-screen">
        <div className="px-6 pt-6 pb-5 border-b border-white/10 mx-0">
          <div className="text-[23px] font-bold leading-none tracking-tight">healthspan</div>
          <div className="mt-2 text-[9px] font-semibold uppercase tracking-[0.14em] text-sidebar-muted">
            Your health, in context
          </div>
        </div>

        <nav aria-label="Primary" className="px-3.5 pt-6">
          <div className="px-3 pb-3 text-[9px] font-semibold uppercase tracking-[0.14em] text-[#7fa39a]">
            Workspace
          </div>
          <div className="space-y-1.5">
            {NAV_ITEMS.map((item) => (
              <NavButton
                key={item.id}
                item={item}
                active={activeView === item.id}
                onClick={() => onNavigate(item.id)}
              />
            ))}
          </div>
        </nav>

        <div className="mx-6 mt-8 border-t border-white/10 pt-6">
          <div className="text-[9px] font-semibold uppercase tracking-[0.14em] text-[#7fa39a]">
            Your data, your choice
          </div>
          <p className="mt-3 text-[11px] leading-relaxed text-[#cad9d4]">
            {cloudAiOn
              ? "Cloud AI is on for this session. Only redacted result lines are sent. You review every extracted value."
              : "Cloud AI is off until you opt in. You review every extracted value."}
          </p>
        </div>

        <div className="mt-auto flex items-center gap-3 px-6 pb-6">
          <div
            aria-hidden="true"
            className="flex h-[34px] w-[34px] shrink-0 items-center justify-center rounded-full bg-sidebar-active text-[10px] font-bold text-white"
          >
            {initials}
          </div>
          <div className="min-w-0">
            <div className="truncate text-[12px] font-semibold">{displayName}</div>
            <div className="text-[10px] text-[#a4bcb6]">
              {userName?.trim() ? "Report owner" : "Local-only session"}
            </div>
          </div>
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        {/* Top bar (mobile / tablet) */}
        <header className="lg:hidden bg-sidebar text-white">
          <div className="flex items-baseline justify-between px-4 pt-4">
            <div className="text-xl font-bold tracking-tight">healthspan</div>
            <div className="text-[9px] font-semibold uppercase tracking-[0.14em] text-sidebar-muted">
              Your health, in context
            </div>
          </div>
          <nav
            aria-label="Primary"
            className="hs-scroll flex gap-1.5 overflow-x-auto px-3 py-3"
          >
            {NAV_ITEMS.map((item) => (
              <NavButton
                key={item.id}
                item={item}
                active={activeView === item.id}
                onClick={() => onNavigate(item.id)}
                compact
              />
            ))}
          </nav>
        </header>

        <main className="mx-auto w-full max-w-[940px] px-4 py-6 sm:px-6 lg:py-[26px] lg:pl-[34px] lg:pr-8 2xl:mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
};

export default AppShell;
