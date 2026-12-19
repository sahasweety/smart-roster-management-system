import React from "react";
import { AlertCircle, Loader2 } from "lucide-react";

export function StatusBadge({
  variant = "neutral",
  children,
}: {
  variant?: "success" | "warning" | "danger" | "info" | "neutral";
  children: React.ReactNode;
}) {
  const styles = {
    success: "bg-[#26865C]/10 text-[#26865C] border-[#26865C]/20",
    warning: "bg-[#E6A23C]/10 text-[#B7791F] border-[#E6A23C]/25",
    danger: "bg-[#DC5656]/10 text-[#DC5656] border-[#DC5656]/25",
    info: "bg-[#3478F6]/10 text-[#3478F6] border-[#3478F6]/20",
    neutral: "bg-[#738096]/10 text-[#738096] border-[#E5E9F0]",
  }[variant];

  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium border ${styles}`}>
      {children}
    </span>
  );
}

export function MetricCard({
  label,
  value,
  subtext,
  icon,
}: {
  label: string;
  value: string | number;
  subtext?: string;
  icon?: React.ReactNode;
}) {
  return (
    <div className="bg-white border border-[#E5E9F0] rounded-lg p-4 shadow-xs">
      <div className="flex items-center justify-between text-[#738096] text-xs font-medium uppercase tracking-wider">
        <span>{label}</span>
        {icon}
      </div>
      <div className="mt-2 text-2xl font-semibold text-[#202939]">{value}</div>
      {subtext && <div className="mt-1 text-xs text-[#738096]">{subtext}</div>}
    </div>
  );
}

export function LoadingState({ label = "Loading data..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center py-12 text-[#738096] text-sm gap-2">
      <Loader2 className="w-4 h-4 animate-spin text-[#3478F6]" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="flex items-center gap-2 p-3 rounded-md bg-[#DC5656]/10 border border-[#DC5656]/25 text-[#DC5656] text-sm">
      <AlertCircle className="w-4 h-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="text-center py-12 px-4 bg-white border border-[#E5E9F0] rounded-lg">
      <p className="text-sm font-medium text-[#202939]">{title}</p>
      <p className="mt-1 text-xs text-[#738096]">{description}</p>
    </div>
  );
}
