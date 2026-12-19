"use client";

import React, { useEffect, useState } from "react";
import { Bot, Send, ShieldCheck, TrendingUp, UserCheck } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { ErrorBanner, LoadingState, StatusBadge } from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

interface PredictiveRisk {
  date: string;
  brand_name: string;
  process_code: string;
  risk_level: string;
  available_staff: number;
  required_staff: number;
  reason: string;
}

interface AskResponse {
  question: string;
  tool_used: string;
  answer: string;
  references: string[];
}

export default function AIIntelligencePage() {
  const [insights, setInsights] = useState<{ total_risks: number; risks: PredictiveRisk[] } | null>(null);
  const [question, setQuestion] = useState("");
  const [askResult, setAskResult] = useState<AskResponse | null>(null);

  const [conflictId, setConflictId] = useState("1");
  const [conflictExp, setConflictExp] = useState<{ explanation: string; recommendations: string[] } | null>(null);

  const [backupForm, setBackupForm] = useState({ brand_id: "1", process_id: "1", date: "2026-12-20" });
  const [backupRes, setBackupRes] = useState<{
    rationale: string;
    assignable_backups: { name: string; score: number }[];
    reassignment_suggestions: { name: string }[];
  } | null>(null);

  const [loading, setLoading] = useState(true);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<{ total_risks: number; risks: PredictiveRisk[] }>("/ai/predictive-insights?days=30")
      .then(setInsights)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load insights"))
      .finally(() => setLoading(false));
  }, []);

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    if (!question.trim()) return;
    setAsking(true);
    setError(null);
    try {
      const res = await apiFetch<AskResponse>("/ai/ask", {
        method: "POST",
        body: JSON.stringify({ question }),
      });
      setAskResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Query failed");
    } finally {
      setAsking(false);
    }
  }

  async function handleExplainConflict(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiFetch<{ explanation: string; recommendations: string[] }>("/ai/explain-conflict", {
        method: "POST",
        body: JSON.stringify({ conflict_id: Number(conflictId) }),
      });
      setConflictExp(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Conflict explanation failed");
    }
  }

  async function handleBackupSearch(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiFetch<{
        rationale: string;
        assignable_backups: { name: string; score: number }[];
        reassignment_suggestions: { name: string }[];
      }>("/ai/backup-recommendations", {
        method: "POST",
        body: JSON.stringify({
          brand_id: Number(backupForm.brand_id),
          process_id: Number(backupForm.process_id),
          date: backupForm.date,
        }),
      });
      setBackupRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Backup search failed");
    }
  }

  return (
    <AppShell title="AI Intelligence Center" breadcrumbs="Intelligence / AI Intelligence">
      <div className="space-y-6">
        <div className="bg-white border border-[#E5E9F0] rounded-lg p-4 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs text-[#202939]">
            <ShieldCheck className="w-4 h-4 text-[#26865C]" />
            <span>Grounded in live backend data. Deterministic engine enforces all scheduling rules.</span>
          </div>
          <StatusBadge variant="success">4 Capabilities Active</StatusBadge>
        </div>

        {error && <ErrorBanner message={error} />}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* 1. Ask Your Roster */}
          <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-4">
            <h2 className="text-sm font-semibold text-[#202939]">Ask Your Roster</h2>
            <form onSubmit={handleAsk} className="flex gap-2">
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask about coverage gaps, pods, or leaves..."
                className="flex-1 px-3 py-2 text-xs border border-[#E5E9F0] rounded-md"
              />
              <button
                type="submit"
                disabled={asking}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-[#3478F6] text-white text-xs font-medium rounded-md disabled:opacity-50"
              >
                <Send className="w-3.5 h-3.5" /> {asking ? "Querying..." : "Ask"}
              </button>
            </form>
            {askResult && (
              <div className="p-3 bg-[#F7F8FA] border border-[#E5E9F0] rounded-md space-y-1.5 text-xs">
                <div className="font-medium text-[#202939]">{askResult.answer}</div>
                {askResult.references.map((r, i) => (
                  <div key={i} className="text-[#738096]">• {r}</div>
                ))}
              </div>
            )}
          </div>

          {/* 2. AI Conflict Explainer */}
          <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-4">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#202939]">
              <Bot className="w-4 h-4 text-[#3478F6]" />
              <span>AI Conflict Explainer</span>
            </div>
            <form onSubmit={handleExplainConflict} className="flex gap-2">
              <input
                type="number"
                min={1}
                value={conflictId}
                onChange={(e) => setConflictId(e.target.value)}
                placeholder="Conflict ID"
                className="w-32 px-3 py-2 text-xs border border-[#E5E9F0] rounded-md"
              />
              <button type="submit" className="px-4 py-2 bg-[#3478F6] text-white text-xs font-medium rounded-md">
                Explain Conflict
              </button>
            </form>
            {conflictExp && (
              <div className="p-3 bg-[#F7F8FA] border border-[#E5E9F0] rounded-md text-xs space-y-1">
                <div className="font-medium text-[#202939]">{conflictExp.explanation}</div>
              </div>
            )}
          </div>
        </div>

        {/* 3. Smart Backup Recommendations */}
        <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#202939]">
            <UserCheck className="w-4 h-4 text-[#3478F6]" />
            <span>Smart Backup Recommendations</span>
          </div>
          <form onSubmit={handleBackupSearch} className="flex flex-wrap gap-2">
            <input
              type="number"
              value={backupForm.brand_id}
              onChange={(e) => setBackupForm({ ...backupForm, brand_id: e.target.value })}
              placeholder="Brand ID"
              className="w-24 px-3 py-1.5 text-xs border border-[#E5E9F0] rounded-md"
            />
            <input
              type="number"
              value={backupForm.process_id}
              onChange={(e) => setBackupForm({ ...backupForm, process_id: e.target.value })}
              placeholder="Process ID"
              className="w-24 px-3 py-1.5 text-xs border border-[#E5E9F0] rounded-md"
            />
            <input
              type="date"
              value={backupForm.date}
              onChange={(e) => setBackupForm({ ...backupForm, date: e.target.value })}
              className="px-3 py-1.5 text-xs border border-[#E5E9F0] rounded-md"
            />
            <button type="submit" className="px-4 py-1.5 bg-[#3478F6] text-white text-xs font-medium rounded-md">
              Find Backups
            </button>
          </form>
          {backupRes && (
            <div className="p-3 bg-[#F7F8FA] border border-[#E5E9F0] rounded-md text-xs space-y-1">
              <div className="font-medium text-[#202939]">{backupRes.rationale}</div>
              <div className="text-[#738096]">
                Assignable: {backupRes.assignable_backups.map((b) => `${b.name} (${b.score})`).join(", ") || "None"}
              </div>
              <div className="text-[#738096]">
                Reassignment Suggestions: {backupRes.reassignment_suggestions.map((s) => s.name).join(", ") || "None"}
              </div>
            </div>
          )}
        </div>

        {/* 4. Predictive Staffing Insights */}
        <div className="bg-white border border-[#E5E9F0] rounded-lg p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#202939]">
              <TrendingUp className="w-4 h-4 text-[#3478F6]" />
              <span>Predictive Staffing Insights (Next 30 Days)</span>
            </div>
            {insights && (
              <StatusBadge variant={insights.total_risks > 0 ? "warning" : "success"}>
                {insights.total_risks} risk(s)
              </StatusBadge>
            )}
          </div>
          {loading && <LoadingState />}
          {!loading && insights && insights.risks.length > 0 && (
            <div className="divide-y divide-[#E5E9F0]">
              {insights.risks.map((r, idx) => (
                <div key={idx} className="py-2 flex items-center justify-between text-xs">
                  <span>
                    <strong className="text-[#202939]">{r.brand_name} ({r.process_code})</strong> · {r.date} — {r.reason}
                  </span>
                  <StatusBadge variant="danger">{r.available_staff}/{r.required_staff} staff</StatusBadge>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
