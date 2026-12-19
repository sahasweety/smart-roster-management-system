"""
Safe, explicit database repair script for existing seeded records.
Updates OperatingCalendar configurations for single-resource vs. multi-resource
brands without dropping, truncating, or deleting existing roster versions or assignments.
"""
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models import Brand, EmployeeBrandProcessAssignment, OperatingCalendar


def repair_seeded_calendars(db: Session) -> dict[str, int]:
    brands = db.query(Brand).order_by(Brand.id).all()
    updated = 0
    for brand in brands:
        distinct_emps = (
            db.query(func.count(func.distinct(EmployeeBrandProcessAssignment.employee_id)))
            .filter(EmployeeBrandProcessAssignment.brand_id == brand.id)
            .scalar()
            or 0
        )
        cal = (
            db.query(OperatingCalendar)
            .filter(OperatingCalendar.brand_id == brand.id, OperatingCalendar.process_id.is_(None))
            .first()
        )
        if not cal:
            continue
        if distinct_emps <= 1:
            cal.calendar_type = "exclude_sundays_and_holidays"
            cal.working_days = [0, 1, 2, 3, 4, 5]
            cal.operates_on_holidays = False
            updated += 1
        else:
            cal.calendar_type = "365_days"
            cal.working_days = [0, 1, 2, 3, 4, 5, 6]
            cal.operates_on_holidays = True
            updated += 1
    db.commit()
    return {"brands_checked": len(brands), "calendars_updated": updated}


def repair_backup_cs_eligibility(db: Session) -> dict[str, int]:
    """
    Idempotently add backup CS (process_id=1) eligibility for employees 14, 17, 20
    on multi-resource brands 13, 14, 15 without duplicating or altering existing records.
    """
    targets = [
        (14, 13, 1),
        (17, 14, 1),
        (20, 15, 1),
    ]
    inserted = 0
    for emp_id, brand_id, proc_id in targets:
        exists = (
            db.query(EmployeeBrandProcessAssignment)
            .filter_by(employee_id=emp_id, brand_id=brand_id, process_id=proc_id)
            .first()
        )
        if not exists:
            db.add(
                EmployeeBrandProcessAssignment(
                    employee_id=emp_id,
                    brand_id=brand_id,
                    process_id=proc_id,
                    is_primary=False,
                    proficiency_level="backup",
                )
            )
            inserted += 1
    db.commit()
    return {"targets_checked": len(targets), "eligibility_inserted": inserted}


if __name__ == "__main__":
    session = SessionLocal()
    try:
        cal_result = repair_seeded_calendars(session)
        elig_result = repair_backup_cs_eligibility(session)
        print("Repair completed:", {**cal_result, **elig_result})
    finally:
        session.close()
