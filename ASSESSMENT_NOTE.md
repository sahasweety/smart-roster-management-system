# DataStraw Assessment Approach Note — RosterFlow

## 1. How employees, brands, processes, and pods are modelled
- **Pods** group employees under a designated `lead_id` (`pods.lead_id -> employees.id`).
- **Employees** carry `max_processes_per_shift`, `mandatory_rest_days_per_week`, and `employment_status`.
- **Eligibility** is modelled via `employee_brand_process_assignments` on `(employee_id, brand_id, process_id)` rather than independent brand and process tables, preventing invalid cross-product assignments.

## 2. How roster generation works
- `generate_monthly_roster()` uses **Google OR-Tools CP-SAT** (`num_search_workers=1`, `random_seed=42`) to solve daily assignments across all active employees, open brand-process calendars, and shift definitions.
- If CP-SAT returns `INFEASIBLE` or `UNKNOWN`, a deterministic greedy fallback runs, and **both** outputs are validated by `validate_roster_period()`.

## 3. How single-resource and multi-resource brands are handled
- **Single-resource brands (80%)**: One dedicated employee can handle multiple eligible processes (e.g., `CS` + `ACC`) within the same shift up to `min(emp.max_processes_per_shift, shift.max_concurrent_processes)`.
- **Multi-resource brands (20%)**: Coverage counts **unique employees** (`eb_{e}_{b}_{p}_{d}`) so one employee working two shifts does not falsely satisfy a headcount of 2.

## 4. What happens when an employee becomes unavailable
- Approved leaves, used comp-offs, and `EmployeeAvailability(is_available=False)` lock `work_day[e, d] == 0`.
- For single-resource brands, `validate_roster_period()` immediately flags a `critical` `coverage_gap` and blocks publishing (`HTTP 422`).
- For multi-resource brands, the engine re-evaluates remaining eligible staff against `min_daily_staff`.

## 5. How conflicting requirements and insufficient staffing are handled
- Mandatory violations (`coverage_gap`, `overlapping_shift`, `capacity_exceeded`, `mandatory_rest_violation`) are separated from soft warnings (`unresolved_rest_boundary`, `weekly_off_preference_miss`).
- Publishing is strictly blocked while any `is_mandatory_violation=True` conflict exists.

## 6. How automation and human control are balanced
- Managers can manually override any cell (`is_manual_override=True`), tracked in `roster_edit_audits`.
- `regenerate-affected` preserves unaffected manual overrides and revalidates them.
- AI recommendations never mutate the database or bypass `validate_assignment_candidate()`.

## 7. How the system scales as employees and brands increase
- CP-SAT variables are pruned to only eligible `(employee, brand, process)` tuples on open calendar dates, keeping the model sparse.
- The frontend Roster Matrix uses sticky employee columns, sticky date headers, and server-side pod/brand/process filters.

## 8. What would be improved with one additional week
- Add an interactive cell-click assignment drawer in `/roster`, run full PostgreSQL + Playwright E2E CI pipelines, and add historical workload analytics for multi-month fairness.
