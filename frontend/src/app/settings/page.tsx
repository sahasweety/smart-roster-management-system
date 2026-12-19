"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { ErrorBanner, LoadingState, StatusBadge } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type { ShiftDefinition, User } from "@/types/rosterflow";

export default function SettingsPage() {
  const [user, setUser] = useState<User | null>(null);
  const [shifts, setShifts] = useState<ShiftDefinition[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<User>("/auth/me"),
      apiFetch<ShiftDefinition[]>("/shifts"),
    ])
      .then(([u, s]) => {
        setUser(u);
        setShifts(s);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load settings"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell title="Settings" breadcrumbs="Management / Settings">
      {loading && <LoadingState />}
      {error && <ErrorBanner message={error} />}
      {!loading && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {user && (
            <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-2">
              <h2 className="text-sm font-semibold text-[#202939]">User Profile &amp; Role</h2>
              <div className="text-xs text-[#738096]">Name: <span className="text-[#202939] font-medium">{user.full_name}</span></div>
              <div className="text-xs text-[#738096]">Email: <span className="text-[#202939] font-medium">{user.email}</span></div>
              <div className="text-xs text-[#738096]">
                Role: <StatusBadge variant="info">{user.role}</StatusBadge>
              </div>
            </div>
          )}

          <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-3">
            <h2 className="text-sm font-semibold text-[#202939]">Shift Definitions</h2>
            <div className="space-y-2">
              {shifts.map((s) => (
                <div key={s.id} className="flex items-center justify-between text-xs border-b border-[#E5E9F0] pb-2">
                  <div>
                    <span className="font-medium text-[#202939]">{s.name}</span>{" "}
                    <span className="text-[#738096]">({s.code})</span>
                  </div>
                  <div className="text-[#738096]">
                    {s.start_time} – {s.end_time} {s.is_overnight ? "(Overnight)" : ""}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
