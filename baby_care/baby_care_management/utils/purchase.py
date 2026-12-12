"""
Simple purchasing: suppliers, purchases of products and miscellaneous expenses,
supplier payments.

Nursery Purchase (submittable)
  total       = Σ lines (qty × rate)
  grand total = total − discount + VAT % of (total − discount)
  Payments are added on the submitted purchase (Record Payment), or in one go
  with "Paid at Purchase". Status: Unpaid → Partly Paid → Paid, Overdue after
  the due date (daily job), Cancelled.
  Submitting updates the last price / date of the products bought.
"""
import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, today

OPEN = ("Unpaid", "Partly Paid", "Overdue")


def currency():
    return frappe.db.get_single_value("Nursery Settings", "default_currency") or frappe.db.get_default("currency") or "TND"


def purchase_status(doc):
    if doc.docstatus == 0:
        return "Draft"
    if doc.docstatus == 2:
        return "Cancelled"
    if flt(doc.outstanding_amount, 3) <= 0:
        return "Paid"
    if doc.due_date and getdate(doc.due_date) < getdate(today()):
        return "Overdue"
    if flt(doc.paid_amount) > 0:
        return "Partly Paid"
    return "Unpaid"


def calculate(doc):
    for row in doc.items:
        row.qty = flt(row.qty) or 1
        if flt(row.rate) < 0:
            frappe.throw(_("Row {0}: the rate cannot be negative.").format(row.idx))
        row.amount = flt(row.qty * flt(row.rate), 3)
        if row.product:
            name, cat = frappe.db.get_value("Nursery Product", row.product, ["product_name", "category"])
            row.description = row.description or name
            row.category = row.category or cat
        row.category = row.category or doc.category or "Other"
    doc.total = flt(sum(flt(r.amount) for r in doc.items), 3)
    if flt(doc.discount_amount) < 0 or flt(doc.discount_amount) > doc.total:
        frappe.throw(_("The discount must be between 0 and the total."))
    if flt(doc.tax_rate) < 0:
        frappe.throw(_("VAT cannot be negative."))
    net = doc.total - flt(doc.discount_amount)
    doc.tax_amount = flt(net * flt(doc.tax_rate) / 100, 3)
    doc.grand_total = flt(net + doc.tax_amount, 3)


def refresh_payments(doc, save=True):
    """paid / outstanding / status from the payment rows of a submitted purchase."""
    doc.paid_amount = flt(sum(flt(p.amount) for p in doc.payments or []), 3)
    doc.outstanding_amount = flt(flt(doc.grand_total) - doc.paid_amount, 3)
    doc.status = purchase_status(doc)
    if save:
        doc.db_set({"paid_amount": doc.paid_amount, "outstanding_amount": doc.outstanding_amount, "status": doc.status},
                   update_modified=True)


def add_payment(doc, amount, payment_date=None, mode_of_payment=None, reference=None):
    if doc.docstatus != 1:
        frappe.throw(_("Submit the purchase before recording a payment."))
    amount = flt(amount, 3)
    if amount <= 0:
        frappe.throw(_("The amount must be greater than zero."))
    if amount > flt(doc.outstanding_amount, 3) + 0.0005:
        frappe.throw(_("{0} is more than the {1} left to pay.").format(
            frappe.format(amount, {"fieldtype": "Currency", "options": doc.currency}),
            frappe.format(doc.outstanding_amount, {"fieldtype": "Currency", "options": doc.currency})))
    payment_date = payment_date or today()
    if getdate(payment_date) < getdate(doc.purchase_date):
        frappe.throw(_("A payment cannot be dated before the purchase."))
    row = doc.append("payments", {"payment_date": payment_date, "amount": amount,
                                  "mode_of_payment": mode_of_payment or "Cash", "reference": reference})
    row.db_insert()
    refresh_payments(doc)
    return doc.status


def update_products(doc):
    for row in doc.items:
        if not row.product:
            continue
        last = frappe.db.get_value("Nursery Product", row.product, "last_purchase_date")
        if not last or getdate(last) <= getdate(doc.purchase_date):
            frappe.db.set_value("Nursery Product", row.product, {"last_price": row.rate, "last_purchase_date": doc.purchase_date},
                                update_modified=False)


def refresh_overdue():
    """Daily: unpaid purchases past their due date become Overdue."""
    for name in frappe.get_all("Nursery Purchase", filters={"docstatus": 1, "status": ("in", ["Unpaid", "Partly Paid"]),
                                                           "due_date": ("<", today())}, pluck="name"):
        doc = frappe.get_doc("Nursery Purchase", name)
        refresh_payments(doc)


def default_due_date(supplier, purchase_date):
    days = cint(frappe.db.get_value("Nursery Supplier", supplier, "payment_terms_days"))
    return add_days(purchase_date, days)


@frappe.whitelist()
def supplier_summary(supplier):
    """Totals for the supplier form."""
    frappe.has_permission("Nursery Purchase", "read", throw=True)
    rows = frappe.get_list("Nursery Purchase", filters={"supplier": supplier, "docstatus": 1},
                           fields=["grand_total", "paid_amount", "outstanding_amount", "purchase_date", "status"],
                           limit_page_length=0)
    year = str(getdate(today()).year)
    return {
        "count": len(rows),
        "total": sum(flt(r.grand_total) for r in rows),
        "this_year": sum(flt(r.grand_total) for r in rows if str(r.purchase_date).startswith(year)),
        "outstanding": sum(flt(r.outstanding_amount) for r in rows),
        "overdue": sum(flt(r.outstanding_amount) for r in rows if r.status == "Overdue"),
        "last_purchase": max((r.purchase_date for r in rows), default=None),
        "currency": currency(),
    }
