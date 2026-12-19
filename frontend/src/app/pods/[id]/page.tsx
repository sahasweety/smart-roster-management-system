"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Search } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { EmptyState, ErrorBanner, LoadingState, StatusBadge } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

interface PodMember {
  id: number;
  employee_code: string;
  name: string;
  email: string;
  employment_status: string;
  max_processes_per_shift: number;
  assigned_brands: string[];
  assigned_processes: string[];
}

interface PodDetails {
  id: number;
  name: string;
  description: string | null;
  lead_name: string | null;
  member_count: number;
  members: PodMember[];
}

function PodDetailContent() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<PodDetails | null>(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    apiFetch<PodDetails>(`/pods/${params.id}/details`)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load pod details"))
      .finally(() => setLoading(false));
  }, [params?.id]);

  const filteredMembers = useMemo(() => {
    if (!data) return [];
    const q = search.toLowerCase().trim();
    if (!q) return data.members;
    return data.members.filter(
      (m) =>
        m.name.toLowerCase().includes(q) ||
        m.employee_code.toLowerCase().includes(q) ||
        m.email.toLowerCase().includes(q)
    );
  }, [data, search]);

  return (
    <AppShell title={data ? data.name : "Pod Details"} breadcrumbs="Workspace / Pods / Pod Details">
      <div className="space-y-5">
        <Link
          href="/pods"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#3478F6] hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Pods
        </Link>

        {loading && <LoadingState />}
        {error && <ErrorBanner message={error} />}

        {data && (
          <>
            <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-base font-semibold text-[#202939]">{data.name}</h2>
                <p className="text-xs text-[#738096] mt-0.5">
                  {data.description || "Operational Pod"} · Pod Lead:{" "}
                  <span className="font-medium text-[#202939]">{data.lead_name || "Unassigned"}</span>
                </p>
              </div>
              <StatusBadge variant="info">{data.member_count} members</StatusBadge>
            </div>

            <div className="relative w-72">
              <Search className="w-3.5 h-3.5 text-[#738096] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search members in pod..."
                className="w-full pl-8 pr-3 py-1.5 text-xs bg-white border border-[#E5E9F0] rounded-md"
              />
            </div>

            {filteredMembers.length === 0 ? (
              <EmptyState title="No members found" description="This pod has no matching employees." />
            ) : (
              <div className="bg-white border border-[#E5E9F0] rounded-lg overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#F7F8FA] border-b border-[#E5E9F0] text-[#738096]">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Employee ID</th>
                      <th className="px-4 py-2.5 font-medium">Full Name</th>
                      <th className="px-4 py-2.5 font-medium">Email</th>
                      <th className="px-4 py-2.5 font-medium">Status</th>
                      <th className="px-4 py-2.5 font-medium">Max Processes/Shift</th>
                      <th className="px-4 py-2.5 font-medium">Assigned Brands &amp; Processes</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5E9F0]">
                    {filteredMembers.map((m) => (
                      <tr key={m.id} className="hover:bg-[#F7F8FA]/60">
                        <td className="px-4 py-2.5 font-medium">{m.employee_code}</td>
                        <td className="px-4 py-2.5 font-medium text-[#202939]">{m.name}</td>
                        <td className="px-4 py-2.5 text-[#738096]">{m.email}</td>
                        <td className="px-4 py-2.5">
                          <StatusBadge variant={m.employment_status === "active" ? "success" : "neutral"}>
                            {m.employment_status}
                          </StatusBadge>
                        </td>
                        <td className="px-4 py-2.5">{m.max_processes_per_shift}</td>
                        <td className="px-4 py-2.5 text-[#738096]">
                          {m.assigned_brands.length > 0
                            ? `${m.assigned_brands.join(", ")} (${m.assigned_processes.join(", ")})`
                            : "None"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}

export default function PodDetailPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <PodDetailContent />
    </Suspense>
  );
}
