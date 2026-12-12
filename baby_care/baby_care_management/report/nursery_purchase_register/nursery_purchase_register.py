import frappe
from frappe import _
from frappe.utils import flt, get_first_day, get_last_day, today


def execute(filters=None):
    filters = frappe._dict(filters or {})
    cur = frappe.db.get_single_value("Nursery Settings", "default_currency") or "TND"
    money = lambda label, fn, w=110: {"label": label, "fieldname": fn, "fieldtype": "Currency", "options": "currency", "width": w}
    columns = [
        {"label": _("Date"), "fieldname": "purchase_date", "fieldtype": "Date", "width": 95},
        {"label": _("Purchase"), "fieldname": "name", "fieldtype": "Link", "options": "Nursery Purchase", "width": 130},
        {"label": _("Supplier"), "fieldname": "supplier_name", "fieldtype": "Data", "width": 170},
        {"label": _("Supplier Invoice No"), "fieldname": "supplier_invoice_no", "fieldtype": "Data", "width": 120},
        {"label": _("Category"), "fieldname": "category", "fieldtype": "Data", "width": 150},
        money(_("Total"), "total"),
        money(_("Discount"), "discount_amount", 90),
        money(_("VAT Amount"), "tax_amount", 90),
        money(_("Grand Total"), "grand_total", 120),
        money(_("Paid"), "paid_amount"),
        money(_("Outstanding"), "outstanding_amount"),
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 95},
        {"label": _("Due Date"), "fieldname": "due_date", "fieldtype": "Date", "width": 95},
        {"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "hidden": 1},
    ]
    f = {"docstatus": 1, "purchase_date": ("between", [filters.from_date or get_first_day(today()), filters.to_date or get_last_day(today())])}
    for key in ("supplier", "category", "status"):
        if filters.get(key):
            f[key] = filters[key]
    rows = frappe.get_list("Nursery Purchase", filters=f, order_by="purchase_date desc, name desc", limit_page_length=0,
                           fields=["name", "purchase_date", "supplier_name", "supplier_invoice_no", "category", "total", "discount_amount",
                                   "tax_amount", "grand_total", "paid_amount", "outstanding_amount", "status", "due_date", "currency"])
    for r in rows:
        r.status = _(r.status)
        r.category = _(r.category) if r.category else ""
    total = sum(flt(r.grand_total) for r in rows)
    paid = sum(flt(r.paid_amount) for r in rows)
    overdue = sum(flt(r.outstanding_amount) for r in rows if r.status == _("Overdue"))
    summary = [
        {"label": _("Purchases"), "value": len(rows), "indicator": "Blue"},
        {"label": _("Total Purchases"), "value": total, "datatype": "Currency", "currency": cur, "indicator": "Blue"},
        {"label": _("Paid"), "value": paid, "datatype": "Currency", "currency": cur, "indicator": "Green"},
        {"label": _("To Pay"), "value": total - paid, "datatype": "Currency", "currency": cur, "indicator": "Orange" if total - paid else "Green"},
        {"label": _("Overdue"), "value": overdue, "datatype": "Currency", "currency": cur, "indicator": "Red" if overdue else "Green"},
    ]
    by_cat = {}
    for r in rows:
        by_cat[r.category or _("Other")] = by_cat.get(r.category or _("Other"), 0) + flt(r.grand_total)
    chart = {"data": {"labels": list(by_cat), "datasets": [{"name": _("Grand Total"), "values": list(by_cat.values())}]},
             "type": "donut", "fieldtype": "Currency", "options": cur} if by_cat else None
    return columns, rows, None, chart, summary
