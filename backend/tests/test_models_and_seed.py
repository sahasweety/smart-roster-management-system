from sqlalchemy import inspect

from app.core.database import Base
from app.models import (
    Brand,
    Employee,
    EmployeeBrandProcessAssignment,
    OperatingCalendar,
    RosterAssignment,
    RosterEmployeeDay,
    RosterPeriod,
    ShiftDefinition,
)


def test_all_core_tables_registered():
    expected_tables = {
        "users",
        "pods",
        "employees",
        "brands",
        "processes",
        "employee_brand_process_assignments",
        "shift_definitions",
        "operating_calendars",
        "coverage_requirements",
        "public_holidays",
        "mandatory_weekly_rest",
        "preferred_weekly_offs",
        "leave_requests",
        "comp_offs",
        "employee_availability",
        "roster_periods",
        "roster_employee_days",
        "roster_assignments",
        "roster_edit_audits",
        "scheduling_conflicts",
        "ai_recommendations",
        "activity_logs",
    }
    assert expected_tables.issubset(set(Base.metadata.tables.keys()))


def test_employee_max_processes_per_shift_column():
    mapper = inspect(Employee)
    assert "max_processes_per_shift" in mapper.columns
    assert "mandatory_rest_days_per_week" in mapper.columns


def test_shift_definition_time_boundaries():
    mapper = inspect(ShiftDefinition)
    for col in ("start_time", "end_time", "is_overnight", "max_concurrent_processes"):
        assert col in mapper.columns


def test_roster_period_partial_unique_index():
    table = RosterPeriod.__table__
    index_names = {idx.name for idx in table.indexes}
    assert "uq_current_published_roster" in index_names


def test_operating_calendar_precedence_indexes():
    table = OperatingCalendar.__table__
    index_names = {idx.name for idx in table.indexes}
    assert "uq_operating_cal_brand_only" in index_names
    assert "uq_operating_cal_brand_process" in index_names


def test_separated_employee_day_and_assignments():
    emp_day_cols = set(inspect(RosterEmployeeDay).columns.keys())
    assign_cols = set(inspect(RosterAssignment).columns.keys())
    assert "day_status" in emp_day_cols
    assert "shift_definition_id" in assign_cols
    assert "day_status" not in assign_cols
