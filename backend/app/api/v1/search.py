from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import (
    Brand,
    Employee,
    EmployeeBrandProcessAssignment,
    Pod,
    Process,
    RosterAssignment,
    RosterPeriod,
    User,
)

router = APIRouter(prefix="/search", tags=["Global Search"])


@router.get("")
def global_search(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
    q: str = Query(min_length=1, max_length=100),
) -> dict:
    pattern = f"%{q.strip()}%"

    pods = db.query(Pod).all()
    pod_map = {p.id: p for p in pods}
    all_emps = db.query(Employee).all()
    emp_map = {e.id: e for e in all_emps}
    all_brands = db.query(Brand).all()
    brand_map = {b.id: b for b in all_brands}
    all_procs = db.query(Process).all()
    proc_map = {p.id: p for p in all_procs}

    all_eligs = db.query(EmployeeBrandProcessAssignment).all()

    latest_period = (
        db.query(RosterPeriod)
        .order_by(RosterPeriod.year.desc(), RosterPeriod.month.desc(), RosterPeriod.version.desc())
        .first()
    )
    latest_assigns = (
        db.query(RosterAssignment)
        .filter(RosterAssignment.roster_period_id == latest_period.id)
        .all()
        if latest_period
        else []
    )

    # 1. Brands
    matched_brands = (
        db.query(Brand)
        .filter(Brand.name.ilike(pattern) | Brand.code.ilike(pattern))
        .limit(8)
        .all()
    )
    brand_results = []
    for b in matched_brands:
        elig_by_emp: dict[int, set[str]] = {}
        for el in all_eligs:
            if el.brand_id == b.id:
                p = proc_map.get(el.process_id)
                if p:
                    elig_by_emp.setdefault(el.employee_id, set()).add(p.name)

        sched_by_emp: dict[int, set[str]] = {}
        for a in latest_assigns:
            if a.brand_id == b.id:
                p = proc_map.get(a.process_id)
                if p:
                    sched_by_emp.setdefault(a.employee_id, set()).add(p.name)

        eligible_list = []
        for eid, pnames in elig_by_emp.items():
            e = emp_map.get(eid)
            if e:
                eligible_list.append(
                    {
                        "id": e.id,
                        "employee_code": e.employee_code,
                        "name": e.name,
                        "employment_status": e.employment_status,
                        "pod_name": pod_map[e.pod_id].name if e.pod_id in pod_map else None,
                        "processes": sorted(pnames),
                    }
                )

        assigned_list = []
        for eid, pnames in sched_by_emp.items():
            e = emp_map.get(eid)
            if e:
                assigned_list.append(
                    {
                        "id": e.id,
                        "employee_code": e.employee_code,
                        "name": e.name,
                        "employment_status": e.employment_status,
                        "pod_name": pod_map[e.pod_id].name if e.pod_id in pod_map else None,
                        "processes": sorted(pnames),
                    }
                )

        brand_results.append(
            {
                "id": b.id,
                "name": b.name,
                "code": b.code,
                "eligible_employees": eligible_list,
                "assigned_employees": assigned_list,
            }
        )

    # 2. Employees
    matched_emps = (
        db.query(Employee)
        .filter(Employee.name.ilike(pattern) | Employee.employee_code.ilike(pattern))
        .limit(8)
        .all()
    )
    emp_results = []
    for e in matched_emps:
        b_names = sorted({brand_map[el.brand_id].code for el in all_eligs if el.employee_id == e.id and el.brand_id in brand_map})
        p_names = sorted({proc_map[el.process_id].name for el in all_eligs if el.employee_id == e.id and el.process_id in proc_map})
        emp_results.append(
            {
                "id": e.id,
                "employee_code": e.employee_code,
                "name": e.name,
                "employment_status": e.employment_status,
                "pod_name": pod_map[e.pod_id].name if e.pod_id in pod_map else None,
                "assigned_brands": b_names,
                "assigned_processes": p_names,
            }
        )

    # 3. Processes
    matched_procs = (
        db.query(Process)
        .filter(Process.name.ilike(pattern) | Process.code.ilike(pattern))
        .limit(8)
        .all()
    )
    proc_results = []
    for p in matched_procs:
        b_codes = sorted({brand_map[el.brand_id].code for el in all_eligs if el.process_id == p.id and el.brand_id in brand_map})
        elig_emps = {el.employee_id for el in all_eligs if el.process_id == p.id}
        sched_emps = {a.employee_id for a in latest_assigns if a.process_id == p.id}
        proc_results.append(
            {
                "id": p.id,
                "name": p.name,
                "code": p.code,
                "associated_brands": b_codes,
                "eligible_employees_count": len(elig_emps),
                "assigned_employees_count": len(sched_emps),
            }
        )

    # 4. Pods
    matched_pods = db.query(Pod).filter(Pod.name.ilike(pattern)).limit(8).all()
    pod_results = []
    for pod in matched_pods:
        lead = emp_map.get(pod.lead_id) if pod.lead_id else None
        members = [e for e in all_emps if e.pod_id == pod.id]
        pod_results.append(
            {
                "id": pod.id,
                "name": pod.name,
                "lead_name": lead.name if lead else None,
                "employee_count": len(members),
            }
        )

    return {
        "query": q,
        "brands": brand_results,
        "employees": emp_results,
        "processes": proc_results,
        "pods": pod_results,
    }
