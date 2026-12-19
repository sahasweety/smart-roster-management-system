"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { AppShell } from "@/components/layout/AppShell";
import { ErrorBanner, LoadingState, StatusBadge } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

interface BrandEmployee {
  id: number;
  employee_code: string;
  name: string;
  pod_name: string | null;
  employment_status: string;
  processes: string[];
}

interface BrandCalendar {
  id: number;
  process_name: string;
  calendar_type: string;
  working_days: number[];
  operates_on_holidays: boolean;
}

interface BrandDetails {
  id: number;
  name: string;
  code: string;
  is_active: boolean;
  eligible_employees: BrandEmployee[];
  assigned_employees: BrandEmployee[];
  operating_calendars: BrandCalendar[];
  coverage_requirements: { id: number; process_name: string; min_daily_staff: number }[];
}

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function formatCalendarDescription(cal: BrandCalendar): string {
  const days = (cal.working_days || []).map((d) => DAY_NAMES[d] ?? String(d)).join(", ");
  const holidayText = cal.operates_on_holidays ? "Operates on public holidays" : "Closed on public holidays";
  return `${days || "No working days"} (${cal.working_days?.length || 0} days/wk) · ${holidayText}`;
}

function BrandDetailContent() {
  const params = useParams<{ id: string }>();
  const [data, setData] = useState<BrandDetails | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    apiFetch<BrandDetails>(`/brands/${params.id}/details`)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load brand details"))
      .finally(() => setLoading(false));
  }, [params?.id]);

  const assignedByEmp = new Map(
    (data?.assigned_employees || []).map((e) => [e.id, new Set(e.processes)])
  );
  const primaryCal = data?.operating_calendars.find((c) => c.process_name === "Brand-wide") || data?.operating_calendars[0];

  return (
    <AppShell title={data ? `${data.name} (${data.code})` : "Brand Details"} breadcrumbs="Workspace / Brands / Details">
      {loading && <LoadingState />}
      {error && <ErrorBanner message={error} />}
      {data && (
        <div className="space-y-6">
          <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold text-[#202939]">{data.name} ({data.code})</h2>
              <p className="text-xs text-[#738096] mt-0.5">
                {data.assigned_employees.length} currently assigned · {data.eligible_employees.length} eligible
              </p>
            </div>
            <StatusBadge variant={data.is_active ? "success" : "neutral"}>
              {data.is_active ? "Active" : "Inactive"}
            </StatusBadge>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-3">
              <div>
                <h3 className="text-sm font-semibold text-[#202939]">Currently Assigned Employees</h3>
                <p className="text-[11px] text-[#738096]">Scheduled in the latest roster period.</p>
              </div>
              {data.assigned_employees.length === 0 ? (
                <p className="text-xs text-[#738096]">No employees currently assigned.</p>
              ) : (
                <div className="divide-y divide-[#E5E9F0]">
                  {data.assigned_employees.map((e) => (
                    <div key={e.id} className="py-2.5 text-xs space-y-1">
                      <div className="font-medium text-[#202939]">
                        {e.name} ({e.employee_code}) {e.pod_name ? `· ${e.pod_name}` : ""}
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {e.processes.map((proc) => (
                          <StatusBadge key={proc} variant="info">{proc}</StatusBadge>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-3">
              <div>
                <h3 className="text-sm font-semibold text-[#202939]">Eligible Employees</h3>
                <p className="text-[11px] text-[#738096]">
                  Eligibility does not mean an employee is assigned to every eligible process.
                </p>
              </div>
              {data.eligible_employees.length === 0 ? (
                <p className="text-xs text-[#738096]">No eligible employees configured.</p>
              ) : (
                <div className="divide-y divide-[#E5E9F0]">
                  {data.eligible_employees.map((e) => {
                    const assignedProcs = assignedByEmp.get(e.id);
                    return (
                      <div key={e.id} className="py-2.5 text-xs space-y-1">
                        <div className="font-medium text-[#202939]">
                          {e.name} ({e.employee_code}) {e.pod_name ? `· ${e.pod_name}` : ""}
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {e.processes.map((proc) => {
                            const isAssigned = assignedProcs?.has(proc);
                            return (
                              <StatusBadge key={proc} variant={isAssigned ? "success" : "neutral"}>
                                {proc} {isAssigned ? "· Assigned" : "· Eligible"}
                              </StatusBadge>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-2">
              <h3 className="text-sm font-semibold text-[#202939]">Operating Calendars</h3>
              {data.operating_calendars.length === 0 ? (
                <p className="text-xs text-[#738096]">No operating calendars configured.</p>
              ) : (
                data.operating_calendars.map((c) => (
                  <div key={c.id} className="text-xs flex flex-col sm:flex-row sm:justify-between border-b border-[#E5E9F0] py-2 gap-1">
                    <span className="font-medium text-[#202939]">{c.process_name}</span>
                    <span className="text-[#738096]">{formatCalendarDescription(c)}</span>
                  </div>
                ))
              )}
            </div>

            <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-2">
              <h3 className="text-sm font-semibold text-[#202939]">Coverage Requirements</h3>
              {data.coverage_requirements.length === 0 ? (
                <p className="text-xs text-[#738096]">No coverage requirements configured.</p>
              ) : (
                data.coverage_requirements.map((r) => (
                  <div key={r.id} className="text-xs flex justify-between items-center border-b border-[#E5E9F0] py-2">
                    <span className="font-medium text-[#202939]">{r.process_name}</span>
                    <span className="text-[#738096]">
                      Min {r.min_daily_staff} staff/day · {primaryCal ? `${primaryCal.working_days.length} days/wk` : "Configured schedule"}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}

export default function BrandDetailPage() {
  return (
    <Suspense fallback={<LoadingState />}>
      <BrandDetailContent />
    </Suspense>
  );
}
