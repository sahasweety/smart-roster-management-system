"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { loginWithEmail } from "@/lib/api";
import { ErrorBanner } from "@/components/ui/Primitives";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("ops.director@rosterflow.io");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await loginWithEmail(email, password);
      router.push("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#F7F8FA] flex items-center justify-center p-4">
      <div className="w-full max-w-sm bg-white border border-[#E5E9F0] rounded-lg p-6 shadow-xs">
        <div className="mb-6">
          <div className="text-base font-semibold text-[#172D4D]">RosterFlow</div>
          <p className="text-xs text-[#738096] mt-0.5">
            Intelligent Workforce Planning &amp; Operations Management
          </p>
        </div>

        {error && <div className="mb-4"><ErrorBanner message={error} /></div>}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-[#202939] mb-1">Work Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              style={{
                backgroundColor: "#000000",
                color: "#FFFFFF",
                caretColor: "#FFFFFF",
                borderColor: "#374151",
              }}
              className="w-full px-3 py-2 text-sm bg-black text-white caret-white placeholder:text-[#9CA3AF] border border-[#374151] rounded-md focus:outline-none focus:border-[#3478F6] focus:ring-1 focus:ring-[#3478F6] [color-scheme:dark] [&:-webkit-autofill]:shadow-[inset_0_0_0_1000px_#000000] [&:-webkit-autofill]:[-webkit-text-fill-color:#ffffff]"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#202939] mb-1">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              style={{
                backgroundColor: "#000000",
                color: "#FFFFFF",
                caretColor: "#FFFFFF",
                borderColor: "#374151",
              }}
              className="w-full px-3 py-2 text-sm bg-black text-white caret-white placeholder:text-[#9CA3AF] border border-[#374151] rounded-md focus:outline-none focus:border-[#3478F6] focus:ring-1 focus:ring-[#3478F6] [color-scheme:dark] [&:-webkit-autofill]:shadow-[inset_0_0_0_1000px_#000000] [&:-webkit-autofill]:[-webkit-text-fill-color:#ffffff]"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="w-full py-2 px-4 bg-[#3478F6] hover:bg-[#2563EB] text-white text-sm font-medium rounded-md transition-colors disabled:opacity-50"
          >
            {loading ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}
