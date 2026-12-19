"use client";

import React, { useEffect, useState } from "react";
import { Plus, Search } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  StatusBadge,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type { Employee, PaginatedResponse } from "@/types/rosterflow";

export default function EmployeesPage() {
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({ employee_code: "", name: "", email: "" });

  async function loadEmployees() {
    setLoading(true);
    setError(null);
    try {
      const q = search ? `?search=${encodeURIComponent(search)}&limit=100` : "?limit=100";
      const res = await apiFetch<PaginatedResponse<Employee>>(`/employees${q}`);
      setEmployees(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load employees");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadEmployees();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiFetch("/employees", { method: "POST", body: JSON.stringify(form) });
      setForm({ employee_code: "", name: "", email: "" });
      setShowAdd(false);
      await loadEmployees();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create employee");
    }
  }

  return (
    <AppShell title="Employee Directory" breadcrumbs="Workspace / Employees">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-[#738096] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search by name or code..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 pr-3 py-2 text-xs bg-white border border-[#E5E9F0] rounded-md w-64 focus:outline-none focus:border-[#3478F6]"
            />
          </div>
          <button
            onClick={() => setShowAdd(!showAdd)}
            className="inline-flex items-center gap-1.5 px-3 py-2 bg-[#3478F6] text-white text-xs font-medium rounded-md hover:bg-[#2563EB]"
          >
            <Plus className="w-3.5 h-3.5" /> Add Employee
          </button>
        </div>

        {showAdd && (
          <form
            onSubmit={handleCreate}
            className="bg-white border border-[#E5E9F0] rounded-lg p-4 grid grid-cols-1 sm:grid-cols-4 gap-3 items-end"
          >
            <div>
              <label className="block text-[11px] font-medium text-[#738096] mb-1">Code</label>
              <input
                required
                value={form.employee_code}
                onChange={(e) => setForm({ ...form, employee_code: e.target.value })}
                placeholder="EMP-1050"
                className="w-full px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-[#738096] mb-1">Name</label>
              <input
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Full Name"
                className="w-full px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md"
              />
            </div>
            <div>
              <label className="block text-[11px] font-medium text-[#738096] mb-1">Email</label>
              <input
                required
                type="email"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                placeholder="name@rosterflow.io"
                className="w-full px-2.5 py-1.5 text-xs border border-[#E5E9F0] rounded-md"
              />
            </div>
            <button
              type="submit"
              className="px-3 py-1.5 bg-[#26865C] text-white text-xs font-medium rounded-md"
            >
              Save Employee
            </button>
          </form>
        )}

        {error && <ErrorBanner message={error} />}
        {loading && <LoadingState />}
        {!loading && employees.length === 0 && (
          <EmptyState title="No employees found" description="Try another search query." />
        )}

        {!loading && employees.length > 0 && (
          <div className="bg-white border border-[#E5E9F0] rounded-lg overflow-hidden">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F7F8FA] border-b border-[#E5E9F0] text-[#738096]">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Code</th>
                  <th className="px-4 py-2.5 font-medium">Name</th>
                  <th className="px-4 py-2.5 font-medium">Email</th>
                  <th className="px-4 py-2.5 font-medium">Max Processes/Shift</th>
                  <th className="px-4 py-2.5 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E9F0]">
                {employees.map((e) => (
                  <tr key={e.id} className="hover:bg-[#F7F8FA]/60">
                    <td className="px-4 py-2.5 font-medium">{e.employee_code}</td>
                    <td className="px-4 py-2.5">{e.name}</td>
                    <td className="px-4 py-2.5 text-[#738096]">{e.email}</td>
                    <td className="px-4 py-2.5">{e.max_processes_per_shift}</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge variant={e.employment_status === "active" ? "success" : "neutral"}>
                        {e.employment_status}
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
