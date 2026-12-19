from datetime import date, timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Brand,
    CoverageRequirement,
    Employee,
    EmployeeBrandProcessAssignment,
    LeaveRequest,
    Pod,
    Process,
    PublicHoliday,
    RosterAssignment,
    RosterPeriod,
    SchedulingConflict,
)
from app.services.ai.provider import generate_llm_explanation
from app.services.roster_validation import check_employee_day_availability, is_brand_process_open


def explain_conflict(db: Session, conflict_id: int) -> dict:
    conflict = db.query(SchedulingConflict).filter(SchedulingConflict.id == conflict_id).first()
    if not conflict:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conflict not found")

    brand = db.query(Brand).filter(Brand.id == conflict.brand_id).first() if conflict.brand_id else None
    proc = db.query(Process).filter(Process.id == conflict.process_id).first() if conflict.process_id else None
    emp = db.query(Employee).filter(Employee.id == conflict.employee_id).first() if conflict.employee_id else None

    facts = [
        f"Conflict Type: {conflict.conflict_type} ({conflict.severity})",
        f"Date: {conflict.date.isoformat()}",
        f"Mandatory Violation: {'Yes' if conflict.is_mandatory_violation else 'No'}",
    ]
    if brand:
        facts.append(f"Brand: {brand.name} ({brand.code})")
    if proc:
        facts.append(f"Process: {proc.name} ({proc.code})")
    if emp:
        facts.append(f"Employee: {emp.name} ({emp.employee_code})")

    fallback = (
        f"Root cause: {conflict.description} "
        f"Recommended action: {conflict.suggested_resolution or 'Review eligibility and assign an available backup.'}"
    )
    explanation, used_llm = generate_llm_explanation(
        prompt=f"Explain this scheduling conflict concisely:\n" + "\n".join(facts) + f"\nDetails: {conflict.description}",
        fallback_text=fallback,
    )

    return {
        "conflict_id": conflict.id,
        "confirmed_facts": facts,
        "explanation": explanation,
        "recommendations": [
            conflict.suggested_resolution or "Assign an eligible available backup employee.",
            "Re-run roster validation after applying any manual override.",
        ],
        "used_llm": used_llm,
    }


def recommend_backups(
    db: Session,
    brand_id: int,
    process_id: int,
    target_date: date,
) -> dict:
    """
    2-Tier deterministic backup recommendation:
    1. assignable_backups: exact (employee, brand, process) eligibility + available.
    2. reassignment_suggestions: cross-brand same-process experience (requires manager approval & eligibility update).
    """
    exact_eligs = (
        db.query(EmployeeBrandProcessAssignment)
        .filter(
            EmployeeBrandProcessAssignment.brand_id == brand_id,
            EmployeeBrandProcessAssignment.process_id == process_id,
        )
        .all()
    )
    exact_emp_ids = {e.employee_id for e in exact_eligs}

    assignable = []
    for el in exact_eligs:
        avail, _ = check_employee_day_availability(db, el.employee_id, target_date)
        if not avail:
            continue
        emp = db.query(Employee).filter(Employee.id == el.employee_id).first()
        if not emp:
            continue
        score = 40 if el.is_primary else 25
        if el.proficiency_level == "primary":
            score += 20
        assignable.append(
            {
                "employee_id": emp.id,
                "employee_code": emp.employee_code,
                "name": emp.name,
                "score": score,
                "proficiency_level": el.proficiency_level,
                "requires_eligibility_update": False,
            }
        )
    assignable.sort(key=lambda x: (-x["score"], x["employee_id"]))

    cross_eligs = (
        db.query(EmployeeBrandProcessAssignment)
        .filter(
            EmployeeBrandProcessAssignment.process_id == process_id,
            EmployeeBrandProcessAssignment.brand_id != brand_id,
        )
        .all()
    )
    suggestions = []
    seen_cross = set()
    for el in cross_eligs:
        if el.employee_id in exact_emp_ids or el.employee_id in seen_cross:
            continue
        avail, _ = check_employee_day_availability(db, el.employee_id, target_date)
        if not avail:
            continue
        emp = db.query(Employee).filter(Employee.id == el.employee_id).first()
        if not emp:
            continue
        seen_cross.add(emp.id)
        suggestions.append(
            {
                "employee_id": emp.id,
                "employee_code": emp.employee_code,
                "name": emp.name,
                "requires_manager_approval": True,
                "requires_eligibility_update": True,
            }
        )

    fallback_summary = (
        f"Found {len(assignable)} immediately assignable backup(s) and "
        f"{len(suggestions)} cross-brand reassignment suggestion(s) for {target_date.isoformat()}."
    )
    rationale, used_llm = generate_llm_explanation(
        prompt=f"Summarize backup options: {fallback_summary}",
        fallback_text=fallback_summary,
    )

    return {
        "brand_id": brand_id,
        "process_id": process_id,
        "date": target_date.isoformat(),
        "assignable_backups": assignable[:5],
        "reassignment_suggestions": suggestions[:5],
        "rationale": rationale,
        "used_llm": used_llm,
    }


def get_predictive_insights(db: Session, start_date: date, days: int = 30) -> dict:
    """Rule-based predictive staffing risk analysis (no ML claims)."""
    reqs = db.query(CoverageRequirement).all()
    risks = []

    for offset in range(days):
        d = start_date + timedelta(days=offset)
        for req in reqs:
            if req.min_daily_staff <= 0 or not is_brand_process_open(db, req.brand_id, req.process_id, d):
                continue
            eligs = (
                db.query(EmployeeBrandProcessAssignment)
                .filter(
                    EmployeeBrandProcessAssignment.brand_id == req.brand_id,
                    EmployeeBrandProcessAssignment.process_id == req.process_id,
                )
                .all()
            )
            available_count = 0
            for el in eligs:
                ok, _ = check_employee_day_availability(db, el.employee_id, d)
                if ok:
                    available_count += 1

            if available_count < req.min_daily_staff:
                brand = db.query(Brand).filter(Brand.id == req.brand_id).first()
                proc = db.query(Process).filter(Process.id == req.process_id).first()
                risks.append(
                    {
                        "date": d.isoformat(),
                        "brand_name": brand.name if brand else str(req.brand_id),
                        "process_code": proc.code if proc else str(req.process_id),
                        "risk_level": "high",
                        "available_staff": available_count,
                        "required_staff": req.min_daily_staff,
                        "reason": "Insufficient available eligible staff (approved leave / single-resource dependency).",
                    }
                )

    return {
        "window_start": start_date.isoformat(),
        "window_days": days,
        "methodology": "Deterministic rule-based risk analysis",
        "total_risks": len(risks),
        "risks": risks[:20],
    }


def ask_your_roster(db: Session, question: str) -> dict:
    """
    Predefined parameterized read-only query router.
    Never generates or executes unrestricted SQL.
    """
    q_lower = question.lower()
    if "gap" in q_lower or "conflict" in q_lower:
        conflicts = (
            db.query(SchedulingConflict)
            .filter(SchedulingConflict.is_resolved.is_(False))
            .limit(10)
            .all()
        )
        return {
            "question": question,
            "tool_used": "get_open_conflicts",
            "answer": (
                f"There are {len(conflicts)} open scheduling conflict(s) in the current view."
                if conflicts
                else "No open scheduling conflicts found."
            ),
            "references": [f"{c.conflict_type} on {c.date}" for c in conflicts],
        }

    if "leave" in q_lower:
        leaves = db.query(LeaveRequest).filter(LeaveRequest.status.in_(["approved", "pending"])).limit(10).all()
        return {
            "question": question,
            "tool_used": "get_upcoming_leaves",
            "answer": f"Found {len(leaves)} approved or pending leave request(s).",
            "references": [f"Employee #{l.employee_id}: {l.start_date} to {l.end_date} ({l.status})" for l in leaves],
        }

    if "pod" in q_lower:
        pods = db.query(Pod).all()
        refs = []
        for p in pods:
            cnt = db.query(Employee).filter(Employee.pod_id == p.id, Employee.employment_status == "active").count()
            refs.append(f"{p.name}: {cnt} active employees")
        return {
            "question": question,
            "tool_used": "get_pod_summary",
            "answer": f"Organization has {len(pods)} operational pods.",
            "references": refs,
        }

    return {
        "question": question,
        "tool_used": "none",
        "answer": "Information unavailable for this specific phrasing. Try asking about coverage gaps, leaves, or pods.",
        "references": [],
    }
