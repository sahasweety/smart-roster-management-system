"use client";

import React, { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { EmptyState, ErrorBanner, LoadingState, StatusBadge } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type { Employee, LeaveRequest, PaginatedResponse, PublicHoliday } from "@/types/rosterflow";

type TabKey = "leaves" | "weekly_offs" | "comp_offs" | "availability" | "holidays";

const DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

interface WeeklyOffRow {
  employee_id: number;
  employee_code: string;
  name: string;
  mandatory_rest_days_per_week: number;
  preferred_day_of_week: number | null;
}

interface CompOffRow {
  id: number;
  employee_id: number;
  earned_date: string;
  used_date: string | null;
  status: string;
}

interface AvailabilityRow {
  id: number;
  employee_id: number;
  date: string;
  is_available: boolean;
  reason: string | null;
}

export default function LeavesPage() {
  const [tab, setTab] = useState<TabKey>("leaves");
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [leaves, setLeaves] = useState<LeaveRequest[]>([]);
  const [weeklyOffs, setWeeklyOffs] = useState<WeeklyOffRow[]>([]);
  const [compOffs, setCompOffs] = useState<CompOffRow[]>([]);
  const [availability, setAvailability] = useState<AvailabilityRow[]>([]);
  const [holidays, setHolidays] = useState<PublicHoliday[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [leaveForm, setLeaveForm] = useState({
    employee_id: "",
    leave_type: "planned",
    start_date: "",
    end_date: "",
    reason: "",
  });
  const [holidayForm, setHolidayForm] = useState({ date: "", name: "", region: "IN" });
  const [availForm, setAvailForm] = useState({ employee_id: "", date: "", reason: "" });
  const [compForm, setCompForm] = useState({ employee_id: "", earned_date: "" });

  async function loadAll() {
    setLoading(true);
    setError(null);
    try {
      const [eRes, lRes, wRes, cRes, aRes, hRes] = await Promise.all([
        apiFetch<PaginatedResponse<Employee>>("/employees?limit=100"),
        apiFetch<PaginatedResponse<LeaveRequest>>("/leaves?limit=100"),
        apiFetch<WeeklyOffRow[]>("/weekly-offs"),
        apiFetch<CompOffRow[]>("/comp-offs"),
        apiFetch<AvailabilityRow[]>("/availability"),
        apiFetch<PublicHoliday[]>("/holidays"),
      ]);
      setEmployees(eRes.items);
      setLeaves(lRes.items);
      setWeeklyOffs(wRes);
      setCompOffs(cRes);
      setAvailability(aRes);
      setHolidays(hRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load leaves & availability");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  const empMap = new Map(employees.map((e) => [e.id, e]));

  async function handleApplyLeave(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiFetch("/leaves", {
        method: "POST",
        body: JSON.stringify({ ...leaveForm, employee_id: Number(leaveForm.employee_id) }),
      });
      setLeaveForm({ employee_id: "", leave_type: "planned", start_date: "", end_date: "", reason: "" });
      setSuccess("Leave request submitted.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit leave");
    }
  }

  async function updateLeaveStatus(id: number, status: "approved" | "rejected") {
    setError(null);
    try {
      await apiFetch(`/leaves/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update leave");
    }
  }

  async function handleAddHoliday(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/holidays", { method: "POST", body: JSON.stringify(holidayForm) });
      setHolidayForm({ date: "", name: "", region: "IN" });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add holiday");
    }
  }

  async function handleAddAvailability(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/availability", {
        method: "PUT",
        body: JSON.stringify({
          employee_id: Number(availForm.employee_id),
          date: availForm.date,
          is_available: false,
          reason: availForm.reason,
        }),
      });
      setAvailForm({ employee_id: "", date: "", reason: "" });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to record unavailability");
    }
  }

  async function handleGrantCompOff(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/comp-offs", {
        method: "POST",
        body: JSON.stringify({
          employee_id: Number(compForm.employee_id),
          earned_date: compForm.earned_date,
          status: "available",
        }),
      });
      setCompForm({ employee_id: "", earned_date: "" });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to grant comp-off");
    }
  }

  const tabs: { key: TabKey; label: string }[] = [
    { key: "leaves", label: `Leave Requests (${leaves.length})` },
    { key: "weekly_offs", label: `Weekly Offs (${weeklyOffs.length})` },
    { key: "comp_offs", label: `Comp-Offs (${compOffs.length})` },
    { key: "availability", label: `Availability (${availability.length})` },
    { key: "holidays", label: `Public Holidays (${holidays.length})` },
  ];

  return (
    <AppShell title="Leaves & Availability" breadcrumbs="Workspace / Leaves & Availability">
      <div className="space-y-5">
        <div className="flex flex-wrap gap-2 border-b border-[#E5E9F0] pb-2">
          {tabs.map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors ${
                tab === t.key ? "bg-[#3478F6] text-white" : "bg-white border border-[#E5E9F0] text-[#738096] hover:text-[#202939]"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {error && <ErrorBanner message={error} />}
        {success && (
          <div className="p-3 rounded-md bg-[#26865C]/10 border border-[#26865C]/25 text-[#26865C] text-xs font-medium">
            {success}
          </div>
        )}
        {loading && <LoadingState />}

        {!loading && tab === "leaves" && (
          <div className="space-y-4">
            <form onSubmit={handleApplyLeave} className="bg-white border border-[#E5E9F0] rounded-lg p-4 grid grid-cols-1 sm:grid-cols-6 gap-2 items-end">
              <select
                required
                value={leaveForm.employee_id}
                onChange={(e) => setLeaveForm({ ...leaveForm, employee_id: e.target.value })}
                className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
              >
                <option value="">Select Employee</option>
                {employees.map((e) => (
                  <option key={e.id} value={e.id}>{e.name}</option>
                ))}
              </select>
              <select
                value={leaveForm.leave_type}
                onChange={(e) => setLeaveForm({ ...leaveForm, leave_type: e.target.value })}
                className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white"
              >
                <option value="planned">Planned</option>
                <option value="casual">Casual</option>
                <option value="sick">Sick</option>
                <option value="emergency">Emergency</option>
              </select>
              <input type="date" required value={leaveForm.start_date} onChange={(e) => setLeaveForm({ ...leaveForm, start_date: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <input type="date" required value={leaveForm.end_date} onChange={(e) => setLeaveForm({ ...leaveForm, end_date: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <input type="text" placeholder="Reason" value={leaveForm.reason} onChange={(e) => setLeaveForm({ ...leaveForm, reason: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <button type="submit" className="inline-flex items-center justify-center gap-1 px-3 py-1.5 bg-[#3478F6] text-white text-xs font-medium rounded-md">
                <Plus className="w-3.5 h-3.5" /> Record Leave
              </button>
            </form>

            {leaves.length === 0 ? (
              <EmptyState title="No leave requests" description="Submit a leave request above." />
            ) : (
              <div className="bg-white border border-[#E5E9F0] rounded-lg overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-[#F7F8FA] border-b border-[#E5E9F0] text-[#738096]">
                    <tr>
                      <th className="px-4 py-2">Employee</th>
                      <th className="px-4 py-2">Dates</th>
                      <th className="px-4 py-2">Type</th>
                      <th className="px-4 py-2">Reason</th>
                      <th className="px-4 py-2">Status</th>
                      <th className="px-4 py-2">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5E9F0]">
                    {leaves.map((l) => {
                      const emp = empMap.get(l.employee_id);
                      return (
                      <tr key={l.id}>
                        <td className="px-4 py-2 font-medium">{emp ? `${emp.name} (${emp.employee_code})` : `#${l.employee_id}`}</td>
                        <td className="px-4 py-2">{l.start_date} → {l.end_date}</td>
                        <td className="px-4 py-2 capitalize">{l.leave_type}</td>
                        <td className="px-4 py-2 text-[#738096]">{l.reason || "—"}</td>
                        <td className="px-4 py-2">
                          <StatusBadge variant={l.status === "approved" ? "success" : l.status === "rejected" ? "danger" : "warning"}>
                            {l.status}
                          </StatusBadge>
                        </td>
                        <td className="px-4 py-2 space-x-2">
                          {l.status === "pending" && (
                            <>
                              <button onClick={() => updateLeaveStatus(l.id, "approved")} className="text-[#26865C] font-medium hover:underline">Approve</button>
                              <button onClick={() => updateLeaveStatus(l.id, "rejected")} className="text-[#DC5656] font-medium hover:underline">Reject</button>
                            </>
                          )}
                        </td>
                      </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {!loading && tab === "weekly_offs" && (
          <div className="bg-white border border-[#E5E9F0] rounded-lg overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F7F8FA] border-b border-[#E5E9F0] text-[#738096]">
                <tr>
                  <th className="px-4 py-2">Code</th>
                  <th className="px-4 py-2">Employee</th>
                  <th className="px-4 py-2">Mandatory Rest Days / Week</th>
                  <th className="px-4 py-2">Preferred Weekly Off</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E9F0]">
                {weeklyOffs.map((w) => (
                  <tr key={w.employee_id}>
                    <td className="px-4 py-2 font-medium">{w.employee_code}</td>
                    <td className="px-4 py-2">{w.name}</td>
                    <td className="px-4 py-2">{w.mandatory_rest_days_per_week} day(s)</td>
                    <td className="px-4 py-2">{w.preferred_day_of_week !== null ? DAY_NAMES[w.preferred_day_of_week] : "Not set"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!loading && tab === "comp_offs" && (
          <div className="space-y-4">
            <form onSubmit={handleGrantCompOff} className="bg-white border border-[#E5E9F0] rounded-lg p-4 flex flex-wrap gap-2 items-end">
              <select required value={compForm.employee_id} onChange={(e) => setCompForm({ ...compForm, employee_id: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white">
                <option value="">Select Employee</option>
                {employees.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
              </select>
              <input type="date" required value={compForm.earned_date} onChange={(e) => setCompForm({ ...compForm, earned_date: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <button type="submit" className="px-3 py-1.5 bg-[#3478F6] text-white text-xs font-medium rounded-md">Grant Comp-Off</button>
            </form>
            <div className="bg-white border border-[#E5E9F0] rounded-lg overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F7F8FA] border-b border-[#E5E9F0] text-[#738096]">
                  <tr>
                    <th className="px-4 py-2">Employee</th>
                    <th className="px-4 py-2">Earned Date</th>
                    <th className="px-4 py-2">Used Date</th>
                    <th className="px-4 py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E5E9F0]">
                  {compOffs.map((c) => {
                    const emp = empMap.get(c.employee_id);
                    return (
                    <tr key={c.id}>
                      <td className="px-4 py-2 font-medium">{emp ? `${emp.name} (${emp.employee_code})` : `#${c.employee_id}`}</td>
                      <td className="px-4 py-2">{c.earned_date}</td>
                      <td className="px-4 py-2">{c.used_date || "—"}</td>
                      <td className="px-4 py-2"><StatusBadge variant={c.status === "available" ? "success" : "neutral"}>{c.status}</StatusBadge></td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {!loading && tab === "availability" && (
          <div className="space-y-4">
            <form onSubmit={handleAddAvailability} className="bg-white border border-[#E5E9F0] rounded-lg p-4 flex flex-wrap gap-2 items-end">
              <select required value={availForm.employee_id} onChange={(e) => setAvailForm({ ...availForm, employee_id: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md bg-white">
                <option value="">Select Employee</option>
                {employees.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
              </select>
              <input type="date" required value={availForm.date} onChange={(e) => setAvailForm({ ...availForm, date: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <input type="text" placeholder="Reason" value={availForm.reason} onChange={(e) => setAvailForm({ ...availForm, reason: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <button type="submit" className="px-3 py-1.5 bg-[#3478F6] text-white text-xs font-medium rounded-md">Mark Unavailable</button>
            </form>
            {availability.length === 0 ? (
              <EmptyState title="No unavailability overrides" description="All active employees follow their standard weekly rest and leave schedules." />
            ) : (
              <div className="bg-white border border-[#E5E9F0] rounded-lg divide-y divide-[#E5E9F0] text-xs">
                {availability.map((a) => {
                  const emp = empMap.get(a.employee_id);
                  return (
                  <div key={a.id} className="px-4 py-2.5 flex justify-between">
                    <span className="font-medium">{emp ? `${emp.name} (${emp.employee_code})` : `#${a.employee_id}`} · {a.date}</span>
                    <span className="text-[#738096]">{a.is_available ? "Available" : `Unavailable (${a.reason || "No reason"})`}</span>
                  </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {!loading && tab === "holidays" && (
          <div className="space-y-4">
            <form onSubmit={handleAddHoliday} className="bg-white border border-[#E5E9F0] rounded-lg p-4 flex flex-wrap gap-2 items-end">
              <input type="date" required value={holidayForm.date} onChange={(e) => setHolidayForm({ ...holidayForm, date: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <input type="text" required placeholder="Holiday Name" value={holidayForm.name} onChange={(e) => setHolidayForm({ ...holidayForm, name: e.target.value })} className="px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <input type="text" value={holidayForm.region} onChange={(e) => setHolidayForm({ ...holidayForm, region: e.target.value })} className="w-20 px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md" />
              <button type="submit" className="px-3 py-1.5 bg-[#3478F6] text-white text-xs font-medium rounded-md">Add Holiday</button>
            </form>
            <div className="bg-white border border-[#E5E9F0] rounded-lg divide-y divide-[#E5E9F0] text-xs">
              {holidays.map((h) => (
                <div key={h.id} className="px-4 py-2.5 flex justify-between">
                  <span className="font-medium">{h.name}</span>
                  <span className="text-[#738096]">{h.date} · {h.region}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
