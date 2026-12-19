"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { ErrorBanner, LoadingState, StatusBadge } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type { Brand, PaginatedResponse, Process } from "@/types/rosterflow";

export default function BrandsProcessesPage() {
  const [brands, setBrands] = useState<Brand[]>([]);
  const [processes, setProcesses] = useState<Process[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<PaginatedResponse<Brand>>("/brands?limit=100"),
      apiFetch<PaginatedResponse<Process>>("/processes?limit=100"),
    ])
      .then(([b, p]) => {
        setBrands(b.items);
        setProcesses(p.items);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load data"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell title="Brands & Processes" breadcrumbs="Workspace / Brands & Processes">
      {loading && <LoadingState />}
      {error && <ErrorBanner message={error} />}
      {!loading && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-white border border-[#E5E9F0] rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-[#E5E9F0] text-sm font-semibold">
              D2C Brands ({brands.length})
            </div>
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F7F8FA] border-b border-[#E5E9F0] text-[#738096]">
                <tr>
                  <th className="px-4 py-2">Code</th>
                  <th className="px-4 py-2">Brand Name</th>
                  <th className="px-4 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E9F0]">
                {brands.map((b) => (
                  <tr key={b.id}>
                    <td className="px-4 py-2 font-medium">{b.code}</td>
                    <td className="px-4 py-2">{b.name}</td>
                    <td className="px-4 py-2">
                      <StatusBadge variant={b.is_active ? "success" : "neutral"}>
                        {b.is_active ? "Active" : "Inactive"}
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="bg-white border border-[#E5E9F0] rounded-lg overflow-hidden">
            <div className="px-4 py-3 border-b border-[#E5E9F0] text-sm font-semibold">
              Operational Processes ({processes.length})
            </div>
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F7F8FA] border-b border-[#E5E9F0] text-[#738096]">
                <tr>
                  <th className="px-4 py-2">Code</th>
                  <th className="px-4 py-2">Process Name</th>
                  <th className="px-4 py-2">Default Min Staff</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E9F0]">
                {processes.map((p) => (
                  <tr key={p.id}>
                    <td className="px-4 py-2 font-medium">{p.code}</td>
                    <td className="px-4 py-2">{p.name}</td>
                    <td className="px-4 py-2">{p.default_min_staffing}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </AppShell>
  );
}
