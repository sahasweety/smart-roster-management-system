"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Search, X } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  MetricCard,
  StatusBadge,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type { Brand, PaginatedResponse, Process, RosterPeriod } from "@/types/rosterflow";

interface EnrichedConflict {
  id: number;
  roster_period_id: number;
  date: string;
  brand_id: number | null;
  brand_name: string | null;
  brand_code: string | null;
  process_id: number | null;
  process_name: string | null;
  process_code: string | null;
  employee_id: number | null;
  employee_name: string | null;
  required_coverage: number | null;
  actual_coverage: number | null;
  conflict_type: string;
  severity: "critical" | "warning";
  is_mandatory_violation: boolean;
  description: string;
  suggested_resolution: string | null;
  is_resolved: boolean;
}

interface ConflictSummary {
  total_active: number;
  critical: number;
  warning: number;
  resolved: number;
}

export default function ConflictsPage() {
  const [periodId, setPeriodId] = useState<number | null>(null);
  const [conflicts, setConflicts] = useState<EnrichedConflict[]>([]);
  const [summary, setSummary] = useState<ConflictSummary>({
    total_active: 0,
    critical: 0,
    warning: 0,
    resolved: 0,
  });
  const [brands, setBrands] = useState<Brand[]>([]);
  const [processes, setProcesses] = useState<Process[]>([]);

  const [search, setSearch] = useState("");
  const [severity, setSeverity] = useState("");
  const [conflictType, setConflictType] = useState("");
  const [brandId, setBrandId] = useState("");
  const [processId, setProcessId] = useState("");

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<RosterPeriod[]>("/rosters/versions"),
      apiFetch<PaginatedResponse<Brand>>("/brands?limit=100"),
      apiFetch<PaginatedResponse<Process>>("/processes?limit=100"),
    ])
      .then(([versions, bRes, pRes]) => {
        setBrands(bRes.items);
        setProcesses(pRes.items);
        if (versions.length > 0) {
          setPeriodId(versions[0].id);
        } else {
          setLoading(false);
        }
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to initialize conflicts");
        setLoading(false);
      });
  }, []);

  async function loadConflicts() {
    if (!periodId) return;
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (severity) params.set("severity", severity);
      if (conflictType) params.set("conflict_type", conflictType);
      if (brandId) params.set("brand_id", brandId);
      if (processId) params.set("process_id", processId);
      const res = await apiFetch<{ summary: ConflictSummary; items: EnrichedConflict[] }>(
        `/rosters/${periodId}/conflicts?${params.toString()}`
      );
      setSummary(res.summary);
      setConflicts(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conflicts");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadConflicts();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [periodId, search, severity, conflictType, brandId, processId]);

  async function handleResolve(id: number) {
    setError(null);
    try {
      await apiFetch(`/rosters/conflicts/${id}/resolve`, { method: "POST" });
      await loadConflicts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cannot resolve conflict");
    }
  }

  function clearFilters() {
    setSearch("");
    setSeverity("");
    setConflictType("");
    setBrandId("");
    setProcessId("");
  }

  return (
    <AppShell title="Coverage & Conflict Center" breadcrumbs="Intelligence / Coverage & Conflicts">
      <div className="space-y-5">
        {/* Summary Stats */}
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <MetricCard label="Active Conflicts" value={summary.total_active} />
          <MetricCard label="Critical" value={summary.critical} />
          <MetricCard label="Warnings" value={summary.warning} />
          <MetricCard label="Resolved" value={summary.resolved} />
          <MetricCard label="Filtered Results" value={conflicts.length} />
        </div>

        {/* Filters */}
        <div className="bg-white border border-[#E5E9F0] rounded-lg p-3 flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-[#738096] absolute left-2.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search brand, process, employee..."
              className="pl-8 pr-3 py-1.5 text-xs border border-[#E5E9F0] rounded-md w-56"
            />
          </div>
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
          >
            <option value="">All Severities</option>
            <option value="critical">Critical</option>
            <option value="warning">Warning</option>
          </select>
          <select
            value={conflictType}
            onChange={(e) => setConflictType(e.target.value)}
            className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
          >
            <option value="">All Types</option>
            <option value="coverage_gap">Coverage Gap</option>
            <option value="leave_conflict">Leave Conflict</option>
            <option value="mandatory_rest_violation">Mandatory Rest</option>
            <option value="overlapping_shift">Overlapping Shift</option>
            <option value="capacity_exceeded">Capacity Exceeded</option>
            <option value="unresolved_rest_boundary">Unresolved Rest Boundary</option>
          </select>
          <select
            value={brandId}
            onChange={(e) => setBrandId(e.target.value)}
            className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
          >
            <option value="">All Brands</option>
            {brands.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name} ({b.code})
              </option>
            ))}
          </select>
          <select
            value={processId}
            onChange={(e) => setProcessId(e.target.value)}
            className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
          >
            <option value="">All Processes</option>
            {processes.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          {(search || severity || conflictType || brandId || processId) && (
            <button
              onClick={clearFilters}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs text-[#738096] hover:text-[#202939]"
            >
              <X className="w-3.5 h-3.5" /> Clear
            </button>
          )}
        </div>

        {loading && <LoadingState />}
        {error && <ErrorBanner message={error} />}
        {!loading && conflicts.length === 0 && (
          <EmptyState
            title="No matching conflicts"
            description="Adjust your filters or run validation on a roster period."
          />
        )}

        {!loading && conflicts.length > 0 && (
          <div className="space-y-3">
            {conflicts.map((c) => (
              <div
                key={c.id}
                className="bg-white border border-[#E5E9F0] rounded-lg p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge variant={c.is_mandatory_violation ? "danger" : "warning"}>
                      {c.severity.toUpperCase()}
                    </StatusBadge>
                    <span className="text-xs font-semibold text-[#202939]">{c.conflict_type}</span>
                    <span className="text-xs text-[#738096]">· {c.date}</span>
                    {c.is_resolved && <StatusBadge variant="success">Resolved</StatusBadge>}
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#202939]">
                    {c.brand_name && (
                      <span>
                        <strong>Brand:</strong> {c.brand_name} ({c.brand_code})
                      </span>
                    )}
                    {c.process_name && (
                      <span>
                        <strong>Process:</strong> {c.process_name}
                      </span>
                    )}
                    {c.employee_name && (
                      <span>
                        <strong>Employee:</strong> {c.employee_name}
                      </span>
                    )}
                    {c.required_coverage !== null && (
                      <span>
                        <strong>Coverage:</strong> {c.actual_coverage ?? 0} / {c.required_coverage} required
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-[#738096]">{c.description}</p>
                  {c.suggested_resolution && (
                    <p className="text-[11px] text-[#3478F6]">
                      Suggested: {c.suggested_resolution}
                    </p>
                  )}
                </div>

                {!c.is_resolved && !c.is_mandatory_violation && (
                  <button
                    onClick={() => handleResolve(c.id)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-[#E5E9F0] rounded-md text-xs font-medium text-[#26865C] hover:bg-[#F7F8FA] shrink-0"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" /> Mark Resolved
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
