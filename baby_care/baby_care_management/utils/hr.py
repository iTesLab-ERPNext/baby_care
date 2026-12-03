"""
Simple HR for teachers: daily attendance and a monthly salary slip.

Attendance (Teacher Attendance, one per teacher and day)
  Present / Late / Half Day / Absent / On Leave (Paid, Sick or Unpaid leave).
  "Late" is set automatically when the check-in is later than the teacher's
  start time (or the default of Nursery Settings) plus the grace period.

Salary slip (Teacher Salary Slip, one per teacher and month, submittable)
  gross            = base salary + allowances
  absence deduction = base salary ÷ working days × unpaid days
  social security  = (gross − absence deduction) × rate %
  net pay          = gross − absence deduction − social security − other deductions

  Unpaid days = Absent (1) + Unpaid Leave (1) + Half Day (0.5) [+ Late (1) when
  late arrivals are not paid]. Days without any attendance record are not
  deducted. Paid and sick leave are paid.
"""
import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, get_first_day, get_last_day, getdate, get_time, today

UNPAID_LEAVE = "Unpaid Leave"


HR_DEFAULTS = {"hr_shift_start": "08:00:00", "hr_shift_end": "17:00:00", "hr_grace_minutes": 10, "hr_working_days": 26,
               "hr_social_security_rate": 0, "hr_late_counts_as_present": 1}


def settings():
    return frappe.get_cached_doc("Nursery Settings")


def ensure_hr_settings():
    """Install / migrate: HR settings that were never configured get their defaults.
    0 working days is impossible, so it marks a site where nobody set them yet."""
    if flt(frappe.db.get_single_value("Nursery Settings", "hr_working_days")) > 0:
        return
    for k, v in HR_DEFAULTS.items():
        frappe.db.set_single_value("Nursery Settings", k, v)
    frappe.clear_document_cache("Nursery Settings", "Nursery Settings")


def currency():
    return frappe.db.get_single_value("Nursery Settings", "default_currency") or frappe.db.get_default("currency") or "TND"


def _minutes(t):
    if not t:
        return None
    t = get_time(t)
    return t.hour * 60 + t.minute


# ── attendance ───────────────────────────────────────────────────────────────
def compute_attendance(doc):
    """Fill late_minutes / working_hours and promote Present → Late."""
    if doc.status in ("Absent", "On Leave"):
        doc.check_in = doc.check_out = None
        doc.late_minutes = 0
        doc.working_hours = 0
        if doc.status != "On Leave":
            doc.leave_type = None
        return
    doc.leave_type = None
    start = frappe.db.get_value("Teacher Profile", doc.teacher, "shift_start") or settings().hr_shift_start
    grace = cint(settings().hr_grace_minutes)
    cin, cout, sm = _minutes(doc.check_in), _minutes(doc.check_out), _minutes(start)
    doc.late_minutes = max(0, cin - sm) if cin is not None and sm is not None else 0
    if doc.status == "Present" and doc.late_minutes > grace:
        doc.status = "Late"
    if doc.status == "Late" and cin is not None and sm is not None and doc.late_minutes <= grace:
        doc.status = "Present"  # check-in corrected
    if cin is not None and cout is not None:
        if cout < cin:
            frappe.throw(_("Check-out cannot be before check-in."))
        doc.working_hours = flt((cout - cin) / 60, 2)
    else:
        doc.working_hours = 0


def attendance_summary(teacher, start_date, end_date):
    """Counts for a period, as used on the salary slip."""
    rows = frappe.get_all("Teacher Attendance", filters={"teacher": teacher, "attendance_date": ("between", [start_date, end_date])},
                          fields=["status", "leave_type", "late_minutes", "working_hours"])
    late_paid = cint(settings().hr_late_counts_as_present)
    out = {"days_present": 0.0, "paid_leave_days": 0.0, "unpaid_days": 0.0, "late_count": 0, "absent": 0, "half_days": 0,
           "working_hours": 0.0, "records": len(rows)}
    for r in rows:
        out["working_hours"] += flt(r.working_hours)
        if r.status == "Present":
            out["days_present"] += 1
        elif r.status == "Late":
            out["late_count"] += 1
            if late_paid:
                out["days_present"] += 1
            else:
                out["unpaid_days"] += 1
        elif r.status == "Half Day":
            out["half_days"] += 1
            out["days_present"] += 0.5
            out["unpaid_days"] += 0.5
        elif r.status == "Absent":
            out["absent"] += 1
            out["unpaid_days"] += 1
        elif r.status == "On Leave":
            if r.leave_type == UNPAID_LEAVE:
                out["unpaid_days"] += 1
            else:
                out["paid_leave_days"] += 1
    out["working_hours"] = flt(out["working_hours"], 2)
    return out


@frappe.whitelist(methods=["POST"])
def mark_attendance(date, rows):
    """Bulk entry from the list view: rows = [{teacher, status, check_in, check_out, leave_type}].
    Creates the day's record or updates the existing one."""
    frappe.has_permission("Teacher Attendance", "create", throw=True)
    rows = frappe.parse_json(rows) if isinstance(rows, str) else rows
    done = 0
    for r in rows or []:
        if not r.get("teacher") or not r.get("status"):
            continue
        name = frappe.db.get_value("Teacher Attendance", {"teacher": r["teacher"], "attendance_date": date}, "name")
        doc = frappe.get_doc("Teacher Attendance", name) if name else frappe.new_doc("Teacher Attendance")
        doc.update({"teacher": r["teacher"], "attendance_date": date, "status": r["status"],
                    "check_in": r.get("check_in") or None, "check_out": r.get("check_out") or None,
                    "leave_type": r.get("leave_type") or ("Paid Leave" if r["status"] == "On Leave" else None)})
        doc.save()
        done += 1
    return {"saved": done}


@frappe.whitelist()
def day_sheet(date=None):
    """Active teachers with their attendance of the day (for the bulk dialog)."""
    frappe.has_permission("Teacher Attendance", "read", throw=True)
    date = date or today()
    s = settings()
    teachers = frappe.get_all("Teacher Profile", filters={"employment_status": ("in", ["Active", "On Leave"])},
                              fields=["name", "full_name", "employment_status", "shift_start", "shift_end"], order_by="full_name")
    existing = {a.teacher: a for a in frappe.get_all("Teacher Attendance", filters={"attendance_date": date},
                                                     fields=["teacher", "status", "check_in", "check_out", "leave_type"])}
    out = []
    for t in teachers:
        a = existing.get(t.name)
        out.append({
            "teacher": t.name, "teacher_name": t.full_name, "recorded": bool(a),
            "status": a.status if a else ("On Leave" if t.employment_status == "On Leave" else "Present"),
            "check_in": str(a.check_in) if a and a.check_in else str(t.shift_start or s.hr_shift_start or ""),
            "check_out": str(a.check_out) if a and a.check_out else str(t.shift_end or s.hr_shift_end or ""),
            "leave_type": a.leave_type if a else None,
        })
    return out


# ── salary slip ──────────────────────────────────────────────────────────────
def period_of(start_date):
    start = get_first_day(start_date)
    return start, get_last_day(start), start.strftime("%Y-%m")


def fill_from_attendance(doc):
    summary = attendance_summary(doc.teacher, doc.start_date, doc.end_date)
    doc.days_present = summary["days_present"]
    doc.paid_leave_days = summary["paid_leave_days"]
    doc.unpaid_days = summary["unpaid_days"]
    doc.late_count = summary["late_count"]
    return summary


def calculate_slip(doc):
    if flt(doc.working_days) <= 0:
        frappe.throw(_("Working days must be greater than zero."))
    if flt(doc.unpaid_days) < 0 or flt(doc.unpaid_days) > flt(doc.working_days):
        frappe.throw(_("Unpaid days must be between 0 and the working days."))
    for row in list(doc.earnings or []) + list(doc.deductions or []):
        if flt(row.amount) < 0:
            frappe.throw(_("Row {0}: amounts cannot be negative.").format(row.idx))
    base = flt(doc.base_salary)
    doc.gross_pay = flt(base + sum(flt(r.amount) for r in doc.earnings or []), 3)
    doc.absence_deduction = flt(base / flt(doc.working_days) * flt(doc.unpaid_days), 3)
    doc.social_security = flt((doc.gross_pay - doc.absence_deduction) * flt(doc.social_security_rate) / 100, 3)
    other = sum(flt(r.amount) for r in doc.deductions or [])
    doc.total_deductions = flt(doc.absence_deduction + doc.social_security + other, 3)
    doc.net_pay = flt(doc.gross_pay - doc.total_deductions, 3)
    if doc.net_pay < 0:
        frappe.throw(_("Deductions are higher than the gross pay ({0}).").format(doc.gross_pay))


def new_slip(teacher, month_start, submit=False):
    start, end, month = period_of(month_start)
    t = frappe.get_doc("Teacher Profile", teacher)
    s = settings()
    slip = frappe.new_doc("Teacher Salary Slip")
    slip.update({
        "teacher": teacher, "start_date": start, "end_date": end, "posting_date": today(),
        "currency": currency(), "working_days": flt(s.hr_working_days) or 26, "base_salary": flt(t.base_salary),
        "social_security_rate": flt(s.hr_social_security_rate), "payment_mode": t.payment_mode or "Bank Transfer",
    })
    slip.insert()
    if submit:
        slip.submit()
    return slip


@frappe.whitelist(methods=["POST"])
def generate_slips(month_start=None):
    """Draft salary slips for every active teacher with a base salary, for one month."""
    frappe.has_permission("Teacher Salary Slip", "create", throw=True)
    start, _end, month = period_of(month_start or add_months(today(), -1))
    created, skipped = [], []
    for t in frappe.get_all("Teacher Profile", filters={"employment_status": ("in", ["Active", "On Leave"])},
                            fields=["name", "full_name"], order_by="full_name"):
        if not flt(frappe.db.get_value("Teacher Profile", t.name, "base_salary")):
            skipped.append(_("{0}: no base salary").format(t.full_name))
            continue
        if frappe.db.exists("Teacher Salary Slip", {"teacher": t.name, "payroll_month": month, "docstatus": ("<", 2)}):
            skipped.append(_("{0}: already has a slip for {1}").format(t.full_name, month))
            continue
        created.append(new_slip(t.name, start).name)
    return {"month": month, "created": created, "skipped": skipped}
