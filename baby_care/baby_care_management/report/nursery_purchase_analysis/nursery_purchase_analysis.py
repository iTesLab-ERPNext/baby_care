"""Purchases grouped by supplier, category, month or product, for a period.

Amounts are taken from the purchase lines and include each purchase's discount
and VAT in proportion, so the totals match the purchases' grand totals."""
import frappe
from frappe import _
from frappe.utils import flt, getdate, today

GROUPS = {"Supplier": "p.supplier_name", "Category": "coalesce(i.category, p.category, 'Other')",
          "Month": "date_format(p.purchase_date, '%%Y-%%m')", "Product": "coalesce(nullif(i.product, ''), i.description)"}


def execute(filters=None):
    filters = frappe._dict(filters or {})
    if not frappe.has_permission("Nursery Purchase", "read"):
        return [], []
    group = filters.group_by if filters.group_by in GROUPS else "Supplier"
    t = getdate(today())
    start, end = filters.from_date or t.replace(month=1, day=1), filters.to_date or t
    cur = frappe.db.get_single_value("Nursery Settings", "default_currency") or "TND"
    cond, args = ["p.docstatus = 1", "p.purchase_date between %(start)s and %(end)s"], {"start": start, "end": end}
    if filters.supplier:
        cond.append("p.supplier = %(supplier)s"); args["supplier"] = filters.supplier
    if filters.category:
        cond.append("coalesce(i.category, p.category) = %(category)s"); args["category"] = filters.category
    rows = frappe.db.sql(f"""
        select {GROUPS[group]} as label, count(distinct p.name) as purchases, sum(i.qty) as qty,
               sum(case when p.total > 0 then i.amount / p.total * p.grand_total else 0 end) as amount,
               min(p.purchase_date) as first_date, max(p.purchase_date) as last_date
        from `tabNursery Purchase Item` i join `tabNursery Purchase` p on p.name = i.parent and i.parenttype = 'Nursery Purchase'
        where {' and '.join(cond)}
        group by label order by {'label' if group == 'Month' else 'amount desc'}""", args, as_dict=True)
    total = sum(flt(r.amount) for r in rows)
    for r in rows:
        r.amount = flt(r.amount, 3)
        r.share = flt(r.amount / total * 100, 1) if total else 0
        r.average = flt(r.amount / r.purchases, 3) if r.purchases else 0
        r.currency = cur
        if group == "Product" and frappe.db.exists("Nursery Product", r.label):
            r.label = frappe.db.get_value("Nursery Product", r.label, "product_name")
        if group == "Category":
            r.label = _(r.label)
    label_col = {"Supplier": _("Supplier"), "Category": _("Category"), "Month": _("Month"), "Product": _("Product")}[group]
    columns = [
        {"label": label_col, "fieldname": "label", "fieldtype": "Data", "width": 220},
        {"label": _("Purchases"), "fieldname": "purchases", "fieldtype": "Int", "width": 95},
        *([{"label": _("Qty"), "fieldname": "qty", "fieldtype": "Float", "width": 80}] if group == "Product" else []),
        {"label": _("Amount"), "fieldname": "amount", "fieldtype": "Currency", "options": "currency", "width": 130},
        {"label": _("% of Total"), "fieldname": "share", "fieldtype": "Percent", "width": 95},
        {"label": _("Average per Purchase"), "fieldname": "average", "fieldtype": "Currency", "options": "currency", "width": 140},
        {"label": _("First"), "fieldname": "first_date", "fieldtype": "Date", "width": 95},
        {"label": _("Last"), "fieldname": "last_date", "fieldtype": "Date", "width": 95},
        {"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "hidden": 1},
    ]
    top = rows if group == "Month" else rows[:10]
    chart = {"data": {"labels": [r.label for r in top], "datasets": [{"name": _("Amount"), "values": [r.amount for r in top]}]},
             "type": "line" if group == "Month" else "bar", "colors": ["#0442A0"], "fieldtype": "Currency", "options": cur} if rows else None
    count = len({n for n in frappe.db.sql_list(f"""select distinct p.name from `tabNursery Purchase Item` i join `tabNursery Purchase` p
                                                   on p.name = i.parent where {' and '.join(cond)}""", args)})
    summary = [
        {"label": _("Total Purchases"), "value": total, "datatype": "Currency", "currency": cur, "indicator": "Blue"},
        {"label": _("Purchases"), "value": count, "indicator": "Blue"},
        {"label": _("Average per Purchase"), "value": flt(total / count, 3) if count else 0, "datatype": "Currency", "currency": cur, "indicator": "Blue"},
        {"label": _("Top") + f" ({label_col})", "value": rows[0].label if rows and group != "Month" else "-", "indicator": "Green"},
    ]
    return columns, rows, None, chart, summary
