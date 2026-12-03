import frappe
from frappe import _
from frappe.utils import add_months, flt, get_first_day, today


def execute(filters=None):
    filters = frappe._dict(filters or {})
    month = filters.payroll_month or get_first_day(add_months(today(), -1)).strftime("%Y-%m")
    cur = frappe.db.get_single_value("Nursery Settings", "default_currency") or "TND"
    money = lambda label, fn, w=110: {"label": label, "fieldname": fn, "fieldtype": "Currency", "options": "currency", "width": w}
    columns = [
        {"label": _("Salary Slip"), "fieldname": "name", "fieldtype": "Link", "options": "Teacher Salary Slip", "width": 140},
        {"label": _("Teacher"), "fieldname": "teacher_name", "fieldtype": "Data", "width": 170},
        {"label": _("Days Worked"), "fieldname": "days_present", "fieldtype": "Float", "width": 95},
        {"label": _("Unpaid Days"), "fieldname": "unpaid_days", "fieldtype": "Float", "width": 95},
        money(_("Base Salary"), "base_salary"),
        money(_("Allowances"), "allowances"),
        money(_("Gross Pay"), "gross_pay"),
        money(_("Absence Deduction"), "absence_deduction", 130),
        money(_("Social Security"), "social_security"),
        money(_("Other Deductions"), "other_deductions", 120),
        money(_("Net Pay"), "net_pay", 120),
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 95},
        {"label": _("Paid On"), "fieldname": "payment_date", "fieldtype": "Date", "width": 100},
        {"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "hidden": 1},
    ]
    f = {"payroll_month": month, "docstatus": ("<", 2) if filters.include_drafts else 1}
    if filters.status:
        f["status"] = filters.status
    rows = frappe.get_list("Teacher Salary Slip", filters=f,
                           fields=["name", "teacher_name", "days_present", "unpaid_days", "base_salary", "gross_pay", "absence_deduction",
                                   "social_security", "total_deductions", "net_pay", "status", "payment_date", "currency"],
                           order_by="teacher_name")
    for r in rows:
        r.allowances = flt(r.gross_pay) - flt(r.base_salary)
        r.other_deductions = flt(r.total_deductions) - flt(r.absence_deduction) - flt(r.social_security)
        r.currency = r.currency or cur
    paid = sum(flt(r.net_pay) for r in rows if r.status == "Paid")
    total = sum(flt(r.net_pay) for r in rows)
    summary = [
        {"label": _("Month"), "value": month, "indicator": "Blue"},
        {"label": _("Salary Slips"), "value": len(rows), "indicator": "Blue"},
        {"label": _("Total Net Pay"), "value": total, "datatype": "Currency", "currency": cur, "indicator": "Blue"},
        {"label": _("Paid"), "value": paid, "datatype": "Currency", "currency": cur, "indicator": "Green"},
        {"label": _("To Pay"), "value": total - paid, "datatype": "Currency", "currency": cur, "indicator": "Red" if total - paid else "Green"},
    ]
    return columns, rows, None, None, summary
