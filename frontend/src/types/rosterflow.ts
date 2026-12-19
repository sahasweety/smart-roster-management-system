export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "admin" | "ops_manager" | "pod_lead" | "viewer";
  is_active: boolean;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface OverviewMetrics {
  total_employees: number;
  total_brands: number;
  total_pods: number;
  active_processes: number;
  roster_status: string;
  roster_period_id: number | null;
  working_today: number;
  on_leave_today: number;
  pending_leaves: number;
  open_conflicts: number;
  critical_conflicts: number;
}

export interface Pod {
  id: number;
  name: string;
  description: string | null;
  lead_id: number | null;
}

export interface Employee {
  id: number;
  employee_code: string;
  name: string;
  email: string;
  pod_id: number | null;
  employment_status: "active" | "inactive" | "on_notice";
  max_processes_per_shift: number;
  mandatory_rest_days_per_week: number;
  skills: string[];
}

export interface Brand {
  id: number;
  name: string;
  code: string;
  is_active: boolean;
}

export interface Process {
  id: number;
  name: string;
  code: string;
  default_min_staffing: number;
  operating_rules: Record<string, unknown>;
}

export interface ShiftDefinition {
  id: number;
  name: string;
  code: string;
  start_time: string;
  end_time: string;
  is_overnight: boolean;
  max_concurrent_processes: number;
}

export interface RosterPeriod {
  id: number;
  month: number;
  year: number;
  version: number;
  parent_version_id: number | null;
  status: "draft" | "validated" | "published" | "archived";
  is_current_published: boolean;
  generated_at: string | null;
  published_at: string | null;
}

export interface RosterAssignment {
  id: number;
  roster_period_id: number;
  employee_id: number;
  brand_id: number;
  process_id: number;
  shift_definition_id: number;
  date: string;
  is_manual_override: boolean;
}

export interface SchedulingConflict {
  id: number;
  roster_period_id: number;
  date: string;
  brand_id: number | null;
  process_id: number | null;
  employee_id: number | null;
  conflict_type: string;
  severity: "critical" | "warning";
  is_mandatory_violation: boolean;
  description: string;
  suggested_resolution: string | null;
  is_resolved: boolean;
}

export interface LeaveRequest {
  id: number;
  employee_id: number;
  start_date: string;
  end_date: string;
  leave_type: string;
  status: "pending" | "approved" | "rejected";
  reason: string | null;
  approved_by: number | null;
}

export interface PublicHoliday {
  id: number;
  date: string;
  name: string;
  region: string;
}
