import frappe
from frappe import _
from frappe.utils import flt, get_first_day, get_last_day, today

from baby_care.baby_care_management.utils.hr import attendance_summary


def execute(filters=None):
    filters = frappe._dict(filters or {})
    start = filters.from_date or get_first_day(today())
    end = filters.to_date or get_last_day(today())
    columns = [
        {"label": _("Teacher"), "fieldname": "teacher", "fieldtype": "Link", "options": "Teacher Profile", "width": 120},
        {"label": _("Name"), "fieldname": "teacher_name", "fieldtype": "Data", "width": 170},
        {"label": _("Present"), "fieldname": "present", "fieldtype": "Int", "width": 85},
        {"label": _("Late"), "fieldname": "late", "fieldtype": "Int", "width": 70},
        {"label": _("Half Days"), "fieldname": "half_days", "fieldtype": "Int", "width": 85},
        {"label": _("Absent"), "fieldname": "absent", "fieldtype": "Int", "width": 80},
        {"label": _("Paid Leave"), "fieldname": "paid_leave", "fieldtype": "Float", "width": 90},
        {"label": _("Days Worked"), "fieldname": "days_worked", "fieldtype": "Float", "width": 100},
        {"label": _("Unpaid Days"), "fieldname": "unpaid_days", "fieldtype": "Float", "width": 100},
        {"label": _("Hours"), "fieldname": "hours", "fieldtype": "Float", "width": 80},
        {"label": _("Late (min)"), "fieldname": "late_minutes", "fieldtype": "Int", "width": 90},
    ]
    tf = {"employment_status": ("in", ["Active", "On Leave"])}
    if filters.teacher:
        tf = {"name": filters.teacher}
    teachers = frappe.get_list("Teacher Profile", filters=tf, fields=["name", "full_name"], order_by="full_name")
    data = []
    for t in teachers:
        if not frappe.has_permission("Teacher Attendance", "read"):
            break
        s = attendance_summary(t.name, start, end)
        late_min = sum(frappe.get_all("Teacher Attendance", filters={"teacher": t.name, "attendance_date": ("between", [start, end])},
                                      pluck="late_minutes"))
        present = frappe.db.count("Teacher Attendance", {"teacher": t.name, "status": "Present", "attendance_date": ("between", [start, end])})
        data.append({
            "teacher": t.name, "teacher_name": t.full_name, "present": present, "late": s["late_count"], "half_days": s["half_days"],
            "absent": s["absent"], "paid_leave": s["paid_leave_days"], "days_worked": s["days_present"],
            "unpaid_days": s["unpaid_days"], "hours": s["working_hours"], "late_minutes": late_min,
        })
    chart = {
        "data": {"labels": [d["teacher_name"] for d in data],
                 "datasets": [{"name": _("Days Worked"), "values": [d["days_worked"] for d in data]},
                              {"name": _("Unpaid Days"), "values": [d["unpaid_days"] for d in data]}]},
        "type": "bar", "colors": ["#29CD42", "#E8222C"],
    } if data else None
    summary = [
        {"label": _("Teachers"), "value": len(data), "indicator": "Blue"},
        {"label": _("Days Worked"), "value": flt(sum(d["days_worked"] for d in data), 1), "indicator": "Green"},
        {"label": _("Unpaid Days"), "value": flt(sum(d["unpaid_days"] for d in data), 1), "indicator": "Red"},
        {"label": _("Late Arrivals"), "value": sum(d["late"] for d in data), "indicator": "Orange"},
    ]
    return columns, data, None, chart, summary
