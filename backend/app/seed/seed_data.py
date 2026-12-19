
from datetime import date, time, timedelta

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    Brand,
    CompOff,
    CoverageRequirement,
    Employee,
    EmployeeBrandProcessAssignment,
    LeaveRequest,
    MandatoryWeeklyRest,
    OperatingCalendar,
    Pod,
    PreferredWeeklyOff,
    Process,
    PublicHoliday,
    ShiftDefinition,
    User,
)


def seed_database(db: Session) -> dict[str, int | str]:
    """
    Populate RosterFlow with realistic enterprise sample data.

    Creates:
    - 4 operational pods
    - 36 employees
    - 15 D2C brands (12 single-resource, 3 multi-resource)
    - 5 operational processes
    - 3 shift definitions, including overnight
    - Employee-brand-process assignments
    - Operating calendars and coverage requirements
    - Public holidays, leaves, comp-offs and weekly rest
    """

    op_counts = {
        "pods": db.query(Pod).count(),
        "employees": db.query(Employee).count(),
        "brands": db.query(Brand).count(),
        "processes": db.query(Process).count(),
        "shifts": db.query(ShiftDefinition).count(),
        "assignments": db.query(EmployeeBrandProcessAssignment).count(),
        "operating_calendars": db.query(OperatingCalendar).count(),
        "coverage_requirements": db.query(CoverageRequirement).count(),
        "public_holidays": db.query(PublicHoliday).count(),
        "mandatory_weekly_rest": db.query(MandatoryWeeklyRest).count(),
        "preferred_weekly_offs": db.query(PreferredWeeklyOff).count(),
        "leave_requests": db.query(LeaveRequest).count(),
        "comp_offs": db.query(CompOff).count(),
    }
    expected_counts = {
        "pods": 4,
        "employees": 36,
        "brands": 15,
        "processes": 5,
        "shifts": 3,
        "assignments": 51,
        "operating_calendars": 18,
        "coverage_requirements": 15,
        "public_holidays": 2,
        "mandatory_weekly_rest": 36,
        "preferred_weekly_offs": 36,
        "leave_requests": 3,
        "comp_offs": 1,
    }
    if op_counts == expected_counts:
        return {"status": "already_seeded"}
    if any(v > 0 for v in op_counts.values()):
        raise ValueError(
            f"Partial or unexpected operational data detected ({op_counts}); aborting without changes."
        )

    try:
        # 1. Demo Users (preserve existing accounts without overwriting hashes or roles)
        admin_user = db.query(User).filter(User.email == "ops.director@rosterflow.io").first()
        if admin_user is None:
            admin_user = User(
                email="ops.director@rosterflow.io",
                full_name="Ananya Sharma",
                hashed_password=hash_password("Admin@123"),
                role="admin",
            )
            db.add(admin_user)

        manager_user = db.query(User).filter(User.email == "manager@rosterflow.io").first()
        if manager_user is None:
            manager_user = User(
                email="manager@rosterflow.io",
                full_name="Rohan Verma",
                hashed_password=hash_password("Manager@123"),
                role="ops_manager",
            )
            db.add(manager_user)
        db.flush()

        # 2. Shift Definitions
        shifts = [
            ShiftDefinition(
                name="Day Shift",
                code="DAY",
                start_time=time(9, 0),
                end_time=time(18, 0),
                is_overnight=False,
                max_concurrent_processes=2,
            ),
            ShiftDefinition(
                name="Afternoon Shift",
                code="AFT",
                start_time=time(14, 0),
                end_time=time(23, 0),
                is_overnight=False,
                max_concurrent_processes=2,
            ),
            ShiftDefinition(
                name="Night Shift",
                code="NIGHT",
                start_time=time(22, 0),
                end_time=time(7, 0),
                is_overnight=True,
                max_concurrent_processes=2,
            ),
        ]

        db.add_all(shifts)
        db.flush()

        # 3. Processes
        process_specs = [
            ("Customer Support", "CS", 1),
            ("Abandoned Cart Conversion", "ACC", 1),
            ("Retention", "RET", 1),
            ("Non-Delivery Report", "NDR", 1),
            ("Escalations", "ESC", 1),
        ]

        processes = [
            Process(
                name=name,
                code=code,
                default_min_staffing=min_staff,
            )
            for name, code, min_staff in process_specs
        ]

        db.add_all(processes)
        db.flush()

        # 4. Operational Pods
        pods = [
            Pod(
                name=f"Pod {i}",
                description=f"D2C Operations Pod {i}",
            )
            for i in range(1, 5)
        ]

        db.add_all(pods)
        db.flush()

        # 5. Employees
        first_names = [
            "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun",
            "Sai", "Reyansh", "Ayaan", "Krishna", "Ishaan",
            "Shaurya", "Atharv", "Dhruv", "Kabir", "Ritvik",
            "Ananya", "Diya", "Saanvi", "Aadhya", "Kiara",
            "Myra", "Pari", "Riya", "Ira", "Meera",
            "Nisha", "Kavya", "Tara", "Neha", "Pooja",
            "Sneha", "Vikram", "Rohan", "Karan", "Nikhil",
            "Siddharth",
        ]

        employees: list[Employee] = []

        for idx in range(36):
            pod = pods[idx % 4]

            employee = Employee(
                employee_code=f"EMP-{1001 + idx}",
                name=(
                    f"{first_names[idx]} Patel"
                    if idx % 3 == 0
                    else f"{first_names[idx]} Nair"
                ),
                email=f"emp{1001 + idx}@rosterflow.io",
                pod_id=pod.id,
                employment_status="active",
                max_processes_per_shift=(
                    2 if idx % 5 != 0 else 3
                ),
                mandatory_rest_days_per_week=1,
                skills=[
                    processes[idx % 5].code,
                    processes[(idx + 1) % 5].code,
                ],
            )

            employees.append(employee)

        db.add_all(employees)
        db.flush()

        # Assign the first four employees as pod leads.
        for idx, pod in enumerate(pods):
            pod.lead_id = employees[idx].id

        # 6. Brands
        brand_names = [
            "AuraSkin",
            "VedaGlow",
            "PureSip",
            "UrbanLoom",
            "ZenithFit",
            "KayaCraft",
            "NutriNest",
            "LuxePaws",
            "BrewBox",
            "SoleStride",
            "EcoHome",
            "GlowRoot",
            "VelvetCart",
            "ApexGear",
            "NovaBeauty",
        ]

        brands = [
            Brand(
                name=name,
                code=name[:4].upper() + f"{idx + 1:02d}",
                is_active=True,
            )
            for idx, name in enumerate(brand_names)
        ]

        db.add_all(brands)
        db.flush()

        # 7. Employee-Brand-Process Assignments
        assignments: list[EmployeeBrandProcessAssignment] = []

        # 12 single-resource brands.
        # One dedicated employee handles CS and ACC.
        for brand_idx in range(12):
            employee = employees[brand_idx]
            brand = brands[brand_idx]

            assignments.extend([
                EmployeeBrandProcessAssignment(
                    employee_id=employee.id,
                    brand_id=brand.id,
                    process_id=processes[0].id,
                    is_primary=True,
                    proficiency_level="primary",
                ),
                EmployeeBrandProcessAssignment(
                    employee_id=employee.id,
                    brand_id=brand.id,
                    process_id=processes[1].id,
                    is_primary=True,
                    proficiency_level="primary",
                ),
            ])

        # 3 multi-resource brands.
        employee_cursor = 12

        for brand_idx in range(12, 15):
            brand = brands[brand_idx]

            for process_idx in range(3):
                employee = employees[employee_cursor % 36]

                assignments.append(
                    EmployeeBrandProcessAssignment(
                        employee_id=employee.id,
                        brand_id=brand.id,
                        process_id=processes[process_idx].id,
                        is_primary=(process_idx == 0),
                        proficiency_level=(
                            "primary" if process_idx < 2 else "backup"
                        ),
                    )
                )

                employee_cursor += 1

        # Additional cross-brand backup assignments.
        for employee_idx in range(21, 36):
            employee = employees[employee_idx]
            brand = brands[employee_idx % 3 + 12]
            process = processes[employee_idx % 5]

            assignments.append(
                EmployeeBrandProcessAssignment(
                    employee_id=employee.id,
                    brand_id=brand.id,
                    process_id=process.id,
                    is_primary=False,
                    proficiency_level="backup",
                )
            )

        db.add_all(assignments)
        # Backup CS eligibility for multi-resource brands (13, 14, 15)
        backup_cs_pairs = [(14, 13, 1), (17, 14, 1), (20, 15, 1)]
        for emp_idx, brand_idx, proc_idx in backup_cs_pairs:
            db.add(
                EmployeeBrandProcessAssignment(
                    employee_id=employees[emp_idx - 1].id,
                    brand_id=brands[brand_idx - 1].id,
                    process_id=processes[proc_idx - 1].id,
                    is_primary=False,
                    proficiency_level="backup",
                )
            )

        # 8. Operating Calendars and Coverage Requirements
        for brand_idx, brand in enumerate(brands):

            if brand_idx % 3 == 0:
                calendar_type = "365_days"
            elif brand_idx % 3 == 1:
                calendar_type = "exclude_public_holidays"
            else:
                calendar_type = "exclude_sundays_and_holidays"

            working_days = (
                [0, 1, 2, 3, 4, 5]
                if calendar_type == "exclude_sundays_and_holidays"
                else [0, 1, 2, 3, 4, 5, 6]
            )

            db.add(
                OperatingCalendar(
                    brand_id=brand.id,
                    process_id=None,
                    calendar_type=calendar_type,
                    working_days=working_days,
                    operates_on_holidays=(
                        calendar_type == "365_days"
                    ),
                )
            )

            # Process-specific Escalations override.
            if brand_idx >= 12:
                db.add(
                    OperatingCalendar(
                        brand_id=brand.id,
                        process_id=processes[4].id,
                        calendar_type="365_days",
                        working_days=[0, 1, 2, 3, 4, 5, 6],
                        operates_on_holidays=True,
                    )
                )

            min_staff = 1 if brand_idx < 12 else 2

            db.add(
                CoverageRequirement(
                    brand_id=brand.id,
                    process_id=processes[0].id,
                    min_daily_staff=min_staff,
                    priority_weight=2,
                )
            )

        # 9. Holidays, Weekly Rest, Leaves and Comp-Offs
        today = date(2026, 12, 18)

        db.add_all([
            PublicHoliday(
                date=date(2026, 12, 25),
                name="Christmas Day",
                region="IN",
            ),
            PublicHoliday(
                date=date(2027, 1, 1),
                name="New Year's Day",
                region="IN",
            ),
        ])

        for idx, employee in enumerate(employees):
            db.add(
                MandatoryWeeklyRest(
                    employee_id=employee.id,
                    min_rest_days=1,
                    effective_from=date(2026, 1, 1),
                )
            )

            db.add(
                PreferredWeeklyOff(
                    employee_id=employee.id,
                    day_of_week=idx % 7,
                )
            )

        # Approved leave on a single-resource brand.
        db.add_all([
            LeaveRequest(
                employee_id=employees[0].id,
                start_date=today + timedelta(days=2),
                end_date=today + timedelta(days=3),
                leave_type="planned",
                status="approved",
                reason="Family event",
                approved_by=manager_user.id,
            ),
            LeaveRequest(
                employee_id=employees[13].id,
                start_date=today + timedelta(days=5),
                end_date=today + timedelta(days=6),
                leave_type="casual",
                status="pending",
                reason="Personal work",
            ),
        ])

        # Used comp-off: the used date must be in the past.
        db.add(
            CompOff(
                employee_id=employees[4].id,
                earned_date=today - timedelta(days=10),
                used_date=today - timedelta(days=4),
                status="used",
            )
        )

        # Commit all sample data together.
        db.commit()

        return {
            "pods": len(pods),
            "employees": len(employees),
            "brands": len(brands),
            "processes": len(processes),
            "assignments": len(assignments),
        }

    except Exception:
        db.rollback()
        raise
