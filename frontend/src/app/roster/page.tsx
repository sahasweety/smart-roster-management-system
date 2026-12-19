"use client";

import React, { useEffect, useMemo, useState } from "react";
import { CheckCircle2, Play, RefreshCw, ShieldAlert } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  StatusBadge,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type {
  Brand,
  Employee,
  PaginatedResponse,
  Pod,
  Process,
  RosterAssignment,
  RosterPeriod,
} from "@/types/rosterflow";

export default function RosterPage() {
  const [month, setMonth] = useState(12);
  const [year, setYear] = useState(2026);
  const [versions, setVersions] = useState<RosterPeriod[]>([]);
  const [selectedPeriodId, setSelectedPeriodId] = useState<number | null>(null);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [brands, setBrands] = useState<Brand[]>([]);
  const [processes, setProcesses] = useState<Process[]>([]);
  const [pods, setPods] = useState<Pod[]>([]);
  const [assignments, setAssignments] = useState<RosterAssignment[]>([]);

  const [podFilter, setPodFilter] = useState<string>("");
  const [brandFilter, setBrandFilter] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const daysInMonth = useMemo(() => new Date(year, month, 0).getDate(), [month, year]);
  const dates = useMemo(
    () =>
      Array.from({ length: daysInMonth }, (_, i) => {
        const d = String(i + 1).padStart(2, "0");
        const m = String(month).padStart(2, "0");
        return `${year}-${m}-${d}`;
      }),
    [daysInMonth, month, year]
  );

  async function loadBase() {
    setLoading(true);
    setError(null);
    try {
      const [vRes, eRes, bRes, pRes, podRes] = await Promise.all([
        apiFetch<RosterPeriod[]>(`/rosters/versions?month=${month}&year=${year}`),
        apiFetch<PaginatedResponse<Employee>>("/employees?limit=100"),
        apiFetch<PaginatedResponse<Brand>>("/brands?limit=100"),
        apiFetch<PaginatedResponse<Process>>("/processes?limit=100"),
        apiFetch<PaginatedResponse<Pod>>("/pods?limit=50"),
      ]);
      setVersions(vRes);
      setEmployees(eRes.items);
      setBrands(bRes.items);
      setProcesses(pRes.items);
      setPods(podRes.items);
      if (vRes.length > 0) {
        setSelectedPeriodId(vRes[0].id);
      } else {
        setSelectedPeriodId(null);
        setAssignments([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load roster data");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadBase();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [month, year]);

  useEffect(() => {
    if (!selectedPeriodId) return;
    const params = new URLSearchParams();
    if (podFilter) params.set("pod_id", podFilter);
    if (brandFilter) params.set("brand_id", brandFilter);
    apiFetch<RosterAssignment[]>(`/rosters/${selectedPeriodId}/assignments?${params.toString()}`)
      .then(setAssignments)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load assignments"));
  }, [selectedPeriodId, podFilter, brandFilter]);

  const brandMap = useMemo(() => new Map(brands.map((b) => [b.id, b.code])), [brands]);
  const procMap = useMemo(() => new Map(processes.map((p) => [p.id, p.code])), [processes]);

  const filteredEmployees = useMemo(() => {
    if (!podFilter) return employees;
    return employees.filter((e) => String(e.pod_id) === podFilter);
  }, [employees, podFilter]);

  const assignmentGrid = useMemo(() => {
    const map = new Map<string, RosterAssignment[]>();
    for (const a of assignments) {
      const key = `${a.employee_id}_${a.date}`;
      const list = map.get(key) || [];
      list.push(a);
      map.set(key, list);
    }
    return map;
  }, [assignments]);

  async function handleGenerate() {
    setError(null);
    setActionMsg(null);
    try {
      const res = await apiFetch<{ roster_period: RosterPeriod; mandatory_conflicts: number }>(
        "/rosters/generate",
        { method: "POST", body: JSON.stringify({ month, year }) }
      );
      setActionMsg(
        `Generated v${res.roster_period.version} (${res.mandatory_conflicts} mandatory conflicts).`
      );
      await loadBase();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed");
    }
  }

  async function handleValidate() {
    if (!selectedPeriodId) return;
    setError(null);
    try {
      const conflicts = await apiFetch<unknown[]>(`/rosters/${selectedPeriodId}/validate`, {
        method: "POST",
      });
      setActionMsg(`Validation complete: ${conflicts.length} conflict(s) detected.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Validation failed");
    }
  }

  async function handlePublish() {
    if (!selectedPeriodId) return;
    setError(null);
    try {
      await apiFetch(`/rosters/${selectedPeriodId}/publish`, { method: "POST" });
      setActionMsg("Roster published successfully.");
      await loadBase();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Publish blocked");
    }
  }

  const currentPeriod = versions.find((v) => v.id === selectedPeriodId);

  return (
    <AppShell title="Roster Management" breadcrumbs="Workspace / Roster Management">
      <div className="space-y-4">
        {/* Toolbar */}
        <div className="bg-white border border-[#E5E9F0] rounded-lg p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={month}
              onChange={(e) => setMonth(Number(e.target.value))}
              className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
            >
              {Array.from({ length: 12 }, (_, i) => (
                <option key={i + 1} value={i + 1}>
                  Month {i + 1}
                </option>
              ))}
            </select>
            <input
              type="number"
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="w-20 px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md"
            />
            <select
              value={podFilter}
              onChange={(e) => setPodFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
            >
              <option value="">All Pods</option>
              {pods.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <select
              value={brandFilter}
              onChange={(e) => setBrandFilter(e.target.value)}
              className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
            >
              <option value="">All Brands</option>
              {brands.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
            {currentPeriod && (
              <StatusBadge variant={currentPeriod.status === "published" ? "success" : "warning"}>
                v{currentPeriod.version} · {currentPeriod.status}
              </StatusBadge>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleGenerate}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#3478F6] hover:bg-[#2563EB] text-white text-xs font-medium rounded-md"
            >
              <Play className="w-3.5 h-3.5" /> Generate Roster
            </button>
            <button
              onClick={handleValidate}
              disabled={!selectedPeriodId}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-[#E5E9F0] bg-white hover:bg-[#F7F8FA] text-xs font-medium rounded-md disabled:opacity-50"
            >
              <ShieldAlert className="w-3.5 h-3.5 text-[#E6A23C]" /> Validate
            </button>
            <button
              onClick={handlePublish}
              disabled={!selectedPeriodId}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#26865C] hover:bg-[#1F6E4B] text-white text-xs font-medium rounded-md disabled:opacity-50"
            >
              <CheckCircle2 className="w-3.5 h-3.5" /> Publish
            </button>
            <button
              onClick={loadBase}
              className="p-1.5 border border-[#E5E9F0] rounded-md hover:bg-[#F7F8FA]"
              title="Refresh"
            >
              <RefreshCw className="w-3.5 h-3.5 text-[#738096]" />
            </button>
          </div>
        </div>

        {actionMsg && (
          <div className="p-3 rounded-md bg-[#26865C]/10 border border-[#26865C]/25 text-[#26865C] text-xs font-medium">
            {actionMsg}
          </div>
        )}
        {error && <ErrorBanner message={error} />}
        {loading && <LoadingState label="Loading monthly roster matrix..." />}

        {!loading && filteredEmployees.length === 0 && (
          <EmptyState
            title="No employees found"
            description="Adjust your pod filter or seed the database."
          />
        )}

        {/* Sticky Monthly Roster Matrix */}
        {!loading && filteredEmployees.length > 0 && (
          <div className="bg-white border border-[#E5E9F0] rounded-lg overflow-hidden">
            <div className="overflow-x-auto max-h-[68vh]">
              <table className="border-collapse text-xs w-max min-w-full">
                <thead className="sticky top-0 z-20 bg-[#F7F8FA] border-b border-[#E5E9F0]">
                  <tr>
                    <th className="sticky left-0 z-30 bg-[#F7F8FA] px-3 py-2.5 text-left font-semibold text-[#202939] border-r border-[#E5E9F0] min-w-[180px]">
                      Employee ({filteredEmployees.length})
                    </th>
                    {dates.map((d) => (
                      <th
                        key={d}
                        className="px-2 py-2.5 text-center font-medium text-[#738096] border-r border-[#E5E9F0] min-w-[74px]"
                      >
                        {d.slice(8)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filteredEmployees.map((emp) => (
                    <tr key={emp.id} className="border-b border-[#E5E9F0] hover:bg-[#F7F8FA]/60">
                      <td className="sticky left-0 z-10 bg-white px-3 py-2 border-r border-[#E5E9F0] font-medium text-[#202939]">
                        <div>{emp.name}</div>
                        <div className="text-[10px] text-[#738096]">{emp.employee_code}</div>
                      </td>
                      {dates.map((d) => {
                        const cell = assignmentGrid.get(`${emp.id}_${d}`) || [];
                        return (
                          <td
                            key={d}
                            className="px-1.5 py-1.5 border-r border-[#E5E9F0] text-center align-top"
                          >
                            {cell.length === 0 ? (
                              <span className="text-[10px] text-[#738096]/50">—</span>
                            ) : (
                              <div className="space-y-0.5">
                                {cell.map((a) => (
                                  <div
                                    key={a.id}
                                    className={`px-1 py-0.5 rounded text-[10px] font-medium ${
                                      a.is_manual_override
                                        ? "bg-[#E6A23C]/15 text-[#B7791F]"
                                        : "bg-[#3478F6]/10 text-[#3478F6]"
                                    }`}
                                  >
                                    {brandMap.get(a.brand_id) || a.brand_id}·
                                    {procMap.get(a.process_id) || a.process_id}
                                  </div>
                                ))}
                              </div>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
