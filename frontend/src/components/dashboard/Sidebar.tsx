"use client";

import { useEffect, useState } from "react";
import { hasAnyTool, useCurrentUser, type CurrentUser } from "@/hooks/useCurrentUser";

// Shown when the user's role opens no page at all
export const NO_ACCESS_PAGE = "no-access";

// Tools each page works with; a page is shown when the user's role has any of them
const DOCUMENTATION_TOOLS = ["retrieve_skills_tool", "query_kg", "sterling_framework_guide"];
const LIVE_STOCK_TOOLS = ["execute_sql_query", "call_oms_api"];
const ERROR_TOOLS = ["get_reprocess_errors"];
const CODE_TOOLS = ["get_ue_schemas", "get_event_templates", "get_api_schema"];

interface SidebarProps {
  selectedSection: string;
  onSelectSection: (sectionId: string) => void;
  isOpen: boolean;
}

interface MenuItem {
  id: string;
  label: string;
  // Shown only if the user's role has one of these tools
  needsTools?: string[];
  // Small label next to the item, e.g. "Sample data"
  badge?: string;
}

interface Section {
  id: string;
  label: string;
  icon: string;
  items: MenuItem[];
  // Shown only if the user's role has one of these tools
  needsTools?: string[];
  // Not yet available to role-based users: shown greyed out as "Coming soon" (admins can use it)
  adminOnlyForNow?: boolean;
  // The group itself has a page (otherwise clicking it opens its first item)
  ownPage?: boolean;
  // Starts the administration block (divider above)
  isAdmin?: boolean;
}

const sections: Section[] = [
  {
    id: "inventory-diagnosis",
    label: "Inventory",
    icon: "📊",
    items: [
      { id: "inventory-explorer", label: "Inventory Explorer", needsTools: DOCUMENTATION_TOOLS },
      { id: "availability", label: "Stock Availability", needsTools: LIVE_STOCK_TOOLS },
      { id: "inventory-errors", label: "Inventory Errors", needsTools: ERROR_TOOLS },
      // Sample data; shown to anyone who has inventory access
      { id: "inventory-rca", label: "Inventory Alerts", badge: "Sample data", needsTools: DOCUMENTATION_TOOLS },
    ],
  },
  {
    id: "code-generation",
    label: "Code Builder",
    icon: "💻",
    items: [],
    needsTools: CODE_TOOLS,
  },
  {
    id: "functional-health",
    label: "Fulfillment Health",
    icon: "💚",
    items: [
      { id: "delayed-orders", label: "Delayed Orders" },
      { id: "at-risk", label: "At-Risk Orders" },
      { id: "fill-rate", label: "Fill Rate (48h)" },
    ],
    ownPage: true,
    adminOnlyForNow: true,
  },
  {
    id: "order-support",
    label: "Order Support",
    icon: "📦",
    items: [
      { id: "order-enquiry", label: "Order Enquiry" },
      { id: "root-cause", label: "Root Cause Analysis" },
    ],
    adminOnlyForNow: true,
  },
  {
    id: "query-generator",
    label: "Query Generator",
    icon: "✨",
    items: [],
    adminOnlyForNow: true,
  },
  {
    id: "playground",
    label: "Playground",
    icon: "🎮",
    items: [],
    adminOnlyForNow: true,
  },
  {
    id: "administration",
    label: "Administration",
    icon: "⚙️",
    items: [
      { id: "rbac", label: "Access Control" },
      { id: "system-config", label: "System Config" },
      { id: "observability", label: "Observability" },
      { id: "billing", label: "Billing" },
    ],
    adminOnlyForNow: true,
    isAdmin: true,
  },
];

// Admins, or everyone when auth is off, can use every menu
function hasFullAccess(user: CurrentUser): boolean {
  return !user.authEnabled || !!user.isAdmin;
}

// Menu for this user: pages whose tools their role lacks are left out; groups with nothing left are hidden
function visibleSections(user: CurrentUser): Section[] {
  const allowed = (needsTools?: string[]) => !needsTools || hasAnyTool(user, needsTools);
  return sections
    .filter((section) => allowed(section.needsTools))
    .map((section) => ({ ...section, items: section.items.filter((item) => allowed(item.needsTools)) }))
    .filter((section) => {
      const original = sections.find((s) => s.id === section.id)!;
      return original.items.length === 0 || section.items.length > 0;
    });
}

function isDisabled(section: Section, user: CurrentUser): boolean {
  return !!section.adminOnlyForNow && !hasFullAccess(user);
}

// Page a group opens when clicked: its own page, or its first item
function landingPage(section: Section): string {
  return section.ownPage || section.items.length === 0 ? section.id : section.items[0].id;
}

function pagesOf(section: Section): string[] {
  const pages = section.items.map((item) => item.id);
  return section.ownPage || pages.length === 0 ? [section.id, ...pages] : pages;
}

const BRAND_ACTIVE = "hover:bg-purple-50 dark:hover:bg-purple-950/30 data-[active=true]:bg-purple-100 dark:data-[active=true]:bg-purple-900/30 data-[active=true]:border-purple-300 dark:data-[active=true]:border-purple-600";
const BRAND_TEXT = "text-purple-700 dark:text-purple-400";

export default function Sidebar({ selectedSection, onSelectSection, isOpen }: SidebarProps) {
  const [expandedSection, setExpandedSection] = useState<string | null>(null);
  const user = useCurrentUser();

  const menu = user ? visibleSections(user) : [];
  const enabled = user ? menu.filter((section) => !isDisabled(section, user)) : [];

  // Start on (or fall back to) the first page this user may open
  useEffect(() => {
    if (!user) return;
    const openable = enabled.flatMap(pagesOf);
    if (openable.length === 0) {
      onSelectSection(NO_ACCESS_PAGE);
    } else if (!openable.includes(selectedSection)) {
      const first = enabled[0];
      setExpandedSection(first.id);
      onSelectSection(landingPage(first));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, selectedSection]);

  if (!isOpen) return null;

  const handleSectionClick = (section: Section) => {
    const containsCurrentPage = pagesOf(section).includes(selectedSection);
    if (expandedSection === section.id && containsCurrentPage) {
      // Clicking the open group again just folds it
      setExpandedSection(null);
      return;
    }
    setExpandedSection(section.id);
    if (!containsCurrentPage) onSelectSection(landingPage(section));
  };

  return (
    <aside className="w-64 border-r border-slate-200/50 dark:border-slate-700/50 bg-slate-50/50 dark:bg-slate-900/50 flex flex-col overflow-hidden transition-colors">
      <nav className="flex-1 overflow-y-auto p-4 space-y-1">
        {!user && <p className="px-4 py-3 text-xs text-slate-400">Loading menu…</p>}

        {user && menu.map((section, idx) => {
          const disabled = isDisabled(section, user);
          const isActive = selectedSection === section.id;
          const isExpanded = expandedSection === section.id && !disabled;
          const hasItems = section.items.length > 0;
          const startsAdminBlock = section.isAdmin && idx > 0 && !menu[idx - 1].isAdmin;
          const startsComingSoonBlock = disabled && idx > 0 && !isDisabled(menu[idx - 1], user);

          return (
            <div key={section.id}>
              {(startsAdminBlock || startsComingSoonBlock) && (
                <div className="my-3 border-t border-slate-200/50 dark:border-slate-700/50"></div>
              )}

              {disabled ? (
                // Shown like any other item, but not clickable
                <div
                  className="w-full flex items-center justify-between gap-3 px-4 py-3 rounded-lg text-left cursor-default select-none"
                  title="Coming soon for your role"
                  aria-disabled="true"
                >
                  <div className="flex items-center gap-3">
                    <span className="text-lg">{section.icon}</span>
                    <span className="font-medium text-sm text-slate-700 dark:text-slate-300">{section.label}</span>
                  </div>
                  <span className="text-[10px] font-medium text-purple-700 dark:text-purple-300 bg-purple-50 dark:bg-purple-900/30 rounded px-1.5 py-0.5">
                    Soon
                  </span>
                </div>
              ) : (
                <button
                  onClick={() => handleSectionClick(section)}
                  data-active={isActive}
                  className={`w-full flex items-center justify-between gap-3 px-4 py-3 rounded-lg border border-transparent transition-all text-left ${BRAND_ACTIVE}`}
                >
                  <div className="flex items-center gap-3">
                    <span className="text-lg">{section.icon}</span>
                    <span className={`font-medium text-sm ${isActive ? "text-slate-900 dark:text-white" : "text-slate-700 dark:text-slate-300"}`}>
                      {section.label}
                    </span>
                  </div>
                  {hasItems && (
                    <svg
                      className={`w-4 h-4 text-slate-600 transition-transform ${isExpanded ? "rotate-180" : ""}`}
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 14l-7 7m0 0l-7-7m7 7V3" />
                    </svg>
                  )}
                </button>
              )}

              {hasItems && isExpanded && (
                <div className="space-y-0.5 mt-1 pl-8 pr-2">
                  {section.items.map((item) => {
                    const isItemActive = selectedSection === item.id;
                    return (
                      <button
                        key={item.id}
                        onClick={() => onSelectSection(item.id)}
                        className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-md border border-transparent text-left text-sm transition-all ${
                          isItemActive
                            ? `${BRAND_TEXT} bg-white dark:bg-slate-800 border-purple-300 dark:border-purple-600 border-opacity-40 font-medium`
                            : `text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100/50 dark:hover:bg-slate-800/50`
                        }`}
                      >
                        <div className="flex items-center gap-2 flex-1 min-w-0">
                          <span className="w-1 h-1 rounded-full bg-current opacity-60 flex-shrink-0"></span>
                          <span className="truncate">{item.label}</span>
                        </div>
                        {item.badge && (
                          <span className="flex-shrink-0 text-[10px] font-medium text-amber-700 dark:text-amber-400 bg-amber-100 dark:bg-amber-900/30 rounded px-1.5 py-0.5">
                            {item.badge}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </nav>

      {/* Footer */}
      <div className="border-t border-slate-200/50 dark:border-slate-700/50 p-3 bg-white/50 dark:bg-slate-900/50 transition-colors">
        <p className="text-xs text-slate-500 dark:text-slate-500 text-center">Surface v1.0</p>
        <p className="text-xs text-slate-400 dark:text-slate-600 text-center">by Plantrix™</p>
      </div>
    </aside>
  );
}
