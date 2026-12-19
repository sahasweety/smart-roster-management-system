"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Briefcase,
  CalendarCheck,
  Layers,
  Users,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "@/components/layout/AppShell";
import {
  ErrorBanner,
  LoadingState,
  MetricCard,
  StatusBadge,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";
import type { OverviewMetrics } from "@/types/rosterflow";

export default function OverviewPage() {
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<OverviewMetrics>("/overview/metrics?month=12&year=2026")
      .then(setMetrics)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load metrics"))
      .finally(() => setLoading(false));
  }, []);

  const chartData = metrics
    ? [
        { name: "Working Today", count: metrics.working_today },
        { name: "On Leave", count: metrics.on_leave_today },
        { name: "Pending Leaves", count: metrics.pending_leaves },
        { name: "Open Conflicts", count: metrics.open_conflicts },
      ]
    : [];

  return (
    <AppShell title="Operations Overview" breadcrumbs="Workspace / Overview">
      {loading && <LoadingState label="Loading operations overview..." />}
      {error && <ErrorBanner message={error} />}
      {metrics && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard
              label="Active Employees"
              value={metrics.total_employees}
              subtext={`${metrics.working_today} scheduled today`}
              icon={<Users className="w-4 h-4 text-[#3478F6]" />}
            />
            <MetricCard
              label="D2C Brands"
              value={metrics.total_brands}
              subtext={`${metrics.active_processes} active processes`}
              icon={<Briefcase className="w-4 h-4 text-[#3478F6]" />}
            />
            <MetricCard
              label="Operational Pods"
              value={metrics.total_pods}
              subtext={`Roster: ${metrics.roster_status}`}
              icon={<Layers className="w-4 h-4 text-[#26865C]" />}
            />
            <MetricCard
              label="Open Conflicts"
              value={metrics.open_conflicts}
              subtext={`${metrics.critical_conflicts} critical violations`}
              icon={<AlertTriangle className="w-4 h-4 text-[#DC5656]" />}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 bg-white border border-[#E5E9F0] rounded-lg p-5">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-[#202939]">
                  Daily Staffing &amp; Risk Breakdown
                </h2>
                <StatusBadge variant={metrics.critical_conflicts > 0 ? "danger" : "success"}>
                  {metrics.critical_conflicts > 0 ? "Action Required" : "Healthy"}
                </StatusBadge>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E5E9F0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#738096" }} />
                    <YAxis tick={{ fontSize: 12, fill: "#738096" }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#3478F6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-4">
              <h2 className="text-sm font-semibold text-[#202939]">Quick Actions</h2>
              <div className="space-y-2">
                <Link
                  href="/roster"
                  className="flex items-center justify-between p-3 rounded-md border border-[#E5E9F0] hover:border-[#3478F6] text-xs font-medium"
                >
                  <span>Open Monthly Roster Matrix</span>
                  <CalendarCheck className="w-4 h-4 text-[#3478F6]" />
                </Link>
                <Link
                  href="/conflicts"
                  className="flex items-center justify-between p-3 rounded-md border border-[#E5E9F0] hover:border-[#3478F6] text-xs font-medium"
                >
                  <span>Review Coverage &amp; Conflicts</span>
                  <AlertTriangle className="w-4 h-4 text-[#E6A23C]" />
                </Link>
                <Link
                  href="/leaves"
                  className="flex items-center justify-between p-3 rounded-md border border-[#E5E9F0] hover:border-[#3478F6] text-xs font-medium"
                >
                  <span>Approve Pending Leaves ({metrics.pending_leaves})</span>
                  <Users className="w-4 h-4 text-[#26865C]" />
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
