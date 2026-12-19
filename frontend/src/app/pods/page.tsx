"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { ErrorBanner, LoadingState, StatusBadge } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type { Employee, PaginatedResponse, Pod } from "@/types/rosterflow";

export default function PodsPage() {
  const [pods, setPods] = useState<Pod[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<PaginatedResponse<Pod>>("/pods?limit=50"),
      apiFetch<PaginatedResponse<Employee>>("/employees?limit=100"),
    ])
      .then(([p, e]) => {
        setPods(p.items);
        setEmployees(e.items);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load pods"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <AppShell title="Pod Management" breadcrumbs="Workspace / Pods">
      {loading && <LoadingState />}
      {error && <ErrorBanner message={error} />}
      {!loading && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {pods.map((pod) => {
            const members = employees.filter((e) => e.pod_id === pod.id);
            const lead = employees.find((e) => e.id === pod.lead_id);
            return (
              <Link
                key={pod.id}
                href={`/pods/${pod.id}`}
                className="block bg-white border border-[#E5E9F0] hover:border-[#3478F6] rounded-lg p-4 space-y-3 transition-colors"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-semibold text-[#202939]">{pod.name}</h3>
                    <p className="text-xs text-[#738096]">{pod.description || "Operational Pod"}</p>
                  </div>
                  <StatusBadge variant="info">{members.length} members</StatusBadge>
                </div>
                <div className="flex items-center justify-between text-xs text-[#738096]">
                  <span>
                    Pod Lead: <span className="font-medium text-[#202939]">{lead ? lead.name : "Unassigned"}</span>
                  </span>
                  <span className="inline-flex items-center gap-1 text-[#3478F6] font-medium">
                    View Members <ArrowRight className="w-3.5 h-3.5" />
                  </span>
                </div>
              </Link>
            );
          })}
        </div>
      )}
    </AppShell>
  );
}
