import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, today

from baby_care.baby_care_management.utils import purchase


class NurseryPurchase(Document):
    def validate(self):
        if getdate(self.purchase_date) > getdate(today()):
            frappe.throw(_("The purchase date cannot be in the future."))
        if not frappe.db.get_value("Nursery Supplier", self.supplier, "is_active"):
            frappe.throw(_("Supplier {0} is inactive.").format(self.supplier_name or self.supplier))
        self.currency = self.currency or purchase.currency()
        self.category = self.category or frappe.db.get_value("Nursery Supplier", self.supplier, "category") or "Other"
        self.due_date = self.due_date or purchase.default_due_date(self.supplier, self.purchase_date)
        if getdate(self.due_date) < getdate(self.purchase_date):
            frappe.throw(_("The due date cannot be before the purchase date."))
        if self.supplier_invoice_no:
            dup = frappe.db.get_value("Nursery Purchase", {"supplier": self.supplier, "supplier_invoice_no": self.supplier_invoice_no,
                                                           "docstatus": ("<", 2), "name": ("!=", self.name)}, "name")
            if dup:
                frappe.throw(_("Supplier invoice {0} is already recorded ({1}).").format(self.supplier_invoice_no, dup), title=_("Duplicate"))
        purchase.calculate(self)
        self.set("payments", [])
        self.paid_amount = 0
        self.outstanding_amount = self.grand_total
        self.status = "Draft"

    def on_submit(self):
        if self.paid_on_purchase:
            purchase.add_payment(self, self.grand_total, self.purchase_date, self.payment_mode, self.supplier_invoice_no)
        else:
            purchase.refresh_payments(self)
        purchase.update_products(self)

    def on_cancel(self):
        self.db_set("status", "Cancelled")

    @frappe.whitelist()
    def record_payment(self, amount, payment_date=None, mode_of_payment=None, reference=None):
        frappe.has_permission("Nursery Purchase", "submit", self.name, throw=True)
        return purchase.add_payment(self, amount, payment_date, mode_of_payment, reference)
