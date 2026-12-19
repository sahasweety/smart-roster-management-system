
"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  AlertTriangle,
  Bot,
  Briefcase,
  CalendarDays,
  CalendarOff,
  Layers,
  LayoutDashboard,
  Search,
  Settings,
  Users,
  Bell,
  LogOut,
  Menu,
  X,
} from "lucide-react";

import {
  apiFetch,
  ApiError,
  getAuthToken,
  setAuthToken,
} from "@/lib/api";

const NAV_SECTIONS = [
  {
    title: "WORKSPACE",
    items: [
      { label: "Overview", href: "/", icon: LayoutDashboard },
      { label: "Roster Management", href: "/roster", icon: CalendarDays },
      { label: "Employees", href: "/employees", icon: Users },
      { label: "Brands & Processes", href: "/brands", icon: Briefcase },
      { label: "Pods", href: "/pods", icon: Layers },
      { label: "Leaves & Availability", href: "/leaves", icon: CalendarOff },
    ],
  },
  {
    title: "INTELLIGENCE",
    items: [
      { label: "Coverage & Conflicts", href: "/conflicts", icon: AlertTriangle },
      { label: "AI Intelligence", href: "/ai", icon: Bot },
    ],
  },
  {
    title: "MANAGEMENT",
    items: [{ label: "Settings", href: "/settings", icon: Settings }],
  },
];

type AuthStatus = "checking" | "authenticated" | "error";

export function AppShell({
  title,
  breadcrumbs,
  children,
}: {
  title: string;
  breadcrumbs?: string;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<{
    brands: { id: number; name: string; code: string; eligible_employees: { name: string; processes: string[] }[]; assigned_employees: { name: string; processes: string[] }[] }[];
    employees: { id: number; employee_code: string; name: string; pod_name: string | null; assigned_brands: string[] }[];
    processes: { id: number; name: string; code: string; eligible_employees_count: number }[];
    pods: { id: number; name: string; lead_name: string | null; employee_count: number }[];
  } | null>(null);
  const [searching, setSearching] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setSearchResults(null);
      return;
    }
    const timer = setTimeout(() => {
      setSearching(true);
      apiFetch<typeof searchResults>(`/search?q=${encodeURIComponent(q)}`)
        .then(setSearchResults)
        .catch(() => setSearchResults(null))
        .finally(() => setSearching(false));
    }, 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const [authStatus, setAuthStatus] = useState<AuthStatus>("checking");

  // Verify the stored token with the backend.
  useEffect(() => {
    let active = true;

    async function verifyAuthentication() {
      const token = getAuthToken();

      if (!token) {
        router.replace("/login");
        return;
      }

      try {
        await apiFetch("/auth/me");

        if (active) {
          setAuthStatus("authenticated");
        }
      } catch (error) {
        if (!active) return;

        if (error instanceof ApiError && error.status === 401) {
          setAuthToken(null);
          router.replace("/login");
        } else {
          setAuthStatus("error");
        }
      }
    }

    verifyAuthentication();

    return () => {
      active = false;
    };
  }, [router]);

  // Show a loading screen while authentication is being verified.
  if (authStatus === "checking") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F8FA]">
        <p className="text-sm text-[#738096]">
          Verifying authentication...
        </p>
      </div>
    );
  }

  // Handle temporary API/network failures.
  if (authStatus === "error") {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-3 bg-[#F7F8FA]">
        <p className="text-sm text-red-600">
          Unable to verify your session. Check your connection.
        </p>

        <button
          onClick={() => window.location.reload()}
          className="px-4 py-2 rounded-md bg-[#3478F6] text-white text-sm hover:bg-blue-700 transition-colors"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex bg-[#F7F8FA] text-[#202939] overflow-x-hidden">
      {/* Mobile Navigation Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={() => setMobileNavOpen(false)}
          />
          <aside className="relative w-64 max-w-[80vw] bg-[#172D4D] text-white flex flex-col z-10">
            <div className="h-14 px-5 flex items-center justify-between border-b border-white/10">
              <div>
                <div className="text-sm font-semibold tracking-tight text-white">RosterFlow</div>
                <div className="text-[11px] text-white/60">Workforce Operations</div>
              </div>
              <button
                aria-label="Close navigation"
                onClick={() => setMobileNavOpen(false)}
                className="p-1 rounded text-white/70 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <nav className="flex-1 px-3 py-4 space-y-6 overflow-y-auto">
              {NAV_SECTIONS.map((section) => (
                <div key={section.title}>
                  <div className="px-2 mb-1.5 text-[10px] font-semibold tracking-wider text-white/45 uppercase">
                    {section.title}
                  </div>
                  <div className="space-y-0.5">
                    {section.items.map((item) => {
                      const Icon = item.icon;
                      const active = pathname === item.href;
                      return (
                        <Link
                          key={item.href}
                          href={item.href}
                          onClick={() => setMobileNavOpen(false)}
                          className={`flex items-center gap-2.5 px-2.5 py-2.5 rounded-md text-xs font-medium transition-colors ${
                            active
                              ? "bg-[#3478F6] text-white"
                              : "text-white/75 hover:bg-white/10 hover:text-white"
                          }`}
                        >
                          <Icon className="w-4 h-4 shrink-0" />
                          <span>{item.label}</span>
                        </Link>
                      );
                    })}
                  </div>
                </div>
              ))}
            </nav>
            <div className="p-3 border-t border-white/10">
              <button
                onClick={() => {
                  setAuthToken(null);
                  window.location.href = "/login";
                }}
                className="w-full flex items-center gap-2 px-2.5 py-2 rounded-md text-xs text-white/70 hover:bg-white/10 hover:text-white transition-colors"
              >
                <LogOut className="w-4 h-4" />
                <span>Sign out</span>
              </button>
            </div>
          </aside>
        </div>
      )}

      {/* Desktop Dark Navy Sidebar */}
      <aside className="hidden md:flex w-60 shrink-0 bg-[#172D4D] text-white flex-col border-r border-[#172D4D]">
        <div className="h-14 px-5 flex items-center border-b border-white/10">
          <div>
            <div className="text-sm font-semibold tracking-tight text-white">
              RosterFlow
            </div>
            <div className="text-[11px] text-white/60">
              Workforce Operations
            </div>
          </div>
        </div>

        <nav className="flex-1 px-3 py-4 space-y-6 overflow-y-auto">
          {NAV_SECTIONS.map((section) => (
            <div key={section.title}>
              <div className="px-2 mb-1.5 text-[10px] font-semibold tracking-wider text-white/45 uppercase">
                {section.title}
              </div>

              <div className="space-y-0.5">
                {section.items.map((item) => {
                  const Icon = item.icon;
                  const active = pathname === item.href;

                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      className={`flex items-center gap-2.5 px-2.5 py-2 rounded-md text-xs font-medium transition-colors ${active
                          ? "bg-[#3478F6] text-white"
                          : "text-white/75 hover:bg-white/10 hover:text-white"
                        }`}
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      <span>{item.label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* Sign Out */}
        <div className="p-3 border-t border-white/10">
          <button
            onClick={() => {
              setAuthToken(null);
              router.replace("/login");
            }}
            className="w-full flex items-center gap-2 px-2.5 py-2 rounded-md text-xs text-white/70 hover:bg-white/10 hover:text-white transition-colors"
          >
            <LogOut className="w-4 h-4" />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white border-b border-[#E5E9F0] px-6 flex items-center justify-between shrink-0">
          <div>
            <div className="text-[11px] text-[#738096]">
              {breadcrumbs || "Workspace"}
            </div>

            <h1 className="text-sm font-semibold text-[#202939]">
              {title}
            </h1>
          </div>

          <div className="flex items-center gap-3">
            <div className="relative block">
              <Search className="w-3.5 h-3.5 text-[#738096] absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    setSearchQuery("");
                    setSearchResults(null);
                  } else if (e.key === "Enter" && searchResults) {
                    if (searchResults.brands.length > 0) {
                      const id = searchResults.brands[0].id;
                      setSearchQuery("");
                      router.push(`/brands/${id}`);
                    } else if (searchResults.employees.length > 0) {
                      setSearchQuery("");
                      router.push("/employees");
                    } else if (searchResults.pods.length > 0) {
                      setSearchQuery("");
                      router.push("/pods");
                    }
                  }
                }}
                placeholder="Search..."
                className="pl-8 pr-3 py-1.5 text-xs bg-[#F7F8FA] border border-[#E5E9F0] rounded-md focus:outline-none focus:border-[#3478F6] w-36 sm:w-72"
              />
              {searchQuery.trim().length >= 2 && (
                <div className="absolute right-0 mt-1.5 w-80 sm:w-96 max-w-[calc(100vw-2rem)] bg-white border border-[#E5E9F0] rounded-lg shadow-lg z-50 max-h-96 overflow-y-auto p-2 text-xs space-y-2">
                  {searching && <div className="p-2 text-[#738096]">Searching...</div>}
                  {!searching && searchResults && (
                    <>
                      {searchResults.brands.length === 0 &&
                        searchResults.employees.length === 0 &&
                        searchResults.processes.length === 0 &&
                        searchResults.pods.length === 0 && (
                          <div className="p-2 text-[#738096]">No matching results.</div>
                        )}
                      {searchResults.brands.length > 0 && (
                        <div>
                          <div className="px-2 py-1 text-[10px] font-semibold text-[#738096] uppercase">Brands</div>
                          {searchResults.brands.map((b) => (
                            <button
                              key={b.id}
                              onClick={() => {
                                setSearchQuery("");
                                router.push(`/brands/${b.id}`);
                              }}
                              className="w-full text-left px-2 py-1.5 rounded hover:bg-[#F7F8FA]"
                            >
                              <div className="font-medium text-[#202939]">{b.name} ({b.code})</div>
                              <div className="text-[11px] text-[#738096]">
                                Assigned: {b.assigned_employees.map((e) => `${e.name} — ${e.processes.join(", ")}`).join("; ") || "No employees currently assigned."}
                              </div>
                              <div className="text-[11px] text-[#738096]">
                                Eligible: {b.eligible_employees.map((e) => e.name).join(", ") || "None"}
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
                      {searchResults.employees.length > 0 && (
                        <div>
                          <div className="px-2 py-1 text-[10px] font-semibold text-[#738096] uppercase">Employees</div>
                          {searchResults.employees.map((e) => (
                            <button
                              key={e.id}
                              onClick={() => {
                                setSearchQuery("");
                                router.push("/employees");
                              }}
                              className="w-full text-left px-2 py-1.5 rounded hover:bg-[#F7F8FA]"
                            >
                              <div className="font-medium text-[#202939]">{e.name} ({e.employee_code})</div>
                              <div className="text-[11px] text-[#738096]">
                                {e.pod_name || "No Pod"} · Brands: {e.assigned_brands.join(", ") || "None"}
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
                      {searchResults.processes.length > 0 && (
                        <div>
                          <div className="px-2 py-1 text-[10px] font-semibold text-[#738096] uppercase">Processes</div>
                          {searchResults.processes.map((p) => (
                            <button
                              key={p.id}
                              onClick={() => {
                                setSearchQuery("");
                                router.push("/brands");
                              }}
                              className="w-full text-left px-2 py-1.5 rounded hover:bg-[#F7F8FA]"
                            >
                              <div className="font-medium text-[#202939]">{p.name} ({p.code})</div>
                              <div className="text-[11px] text-[#738096]">{p.eligible_employees_count} eligible staff</div>
                            </button>
                          ))}
                        </div>
                      )}
                      {searchResults.pods.length > 0 && (
                        <div>
                          <div className="px-2 py-1 text-[10px] font-semibold text-[#738096] uppercase">Pods</div>
                          {searchResults.pods.map((pod) => (
                            <button
                              key={pod.id}
                              onClick={() => {
                                setSearchQuery("");
                                router.push("/pods");
                              }}
                              className="w-full text-left px-2 py-1.5 rounded hover:bg-[#F7F8FA]"
                            >
                              <div className="font-medium text-[#202939]">{pod.name}</div>
                              <div className="text-[11px] text-[#738096]">
                                Lead: {pod.lead_name || "Unassigned"} · {pod.employee_count} members
                              </div>
                            </button>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>

            <button
              aria-label="Notifications"
              className="p-1.5 rounded-md border border-[#E5E9F0] text-[#738096] hover:text-[#202939] hover:bg-[#F7F8FA]"
            >
              <Bell className="w-4 h-4" />
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 overflow-x-hidden">
          {children}
        </main>
      </div>
    </div>
  );
}
