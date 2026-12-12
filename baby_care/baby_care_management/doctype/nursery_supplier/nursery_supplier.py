import frappe
from frappe import _
from frappe.model.document import Document


class NurserySupplier(Document):
    def validate(self):
        self.supplier_name = (self.supplier_name or "").strip()
        other = frappe.db.get_value("Nursery Supplier", {"supplier_name": self.supplier_name, "name": ("!=", self.name)}, "name")
        if other:
            frappe.throw(_("A supplier named {0} already exists ({1}).").format(self.supplier_name, other))
        if self.email:
            frappe.utils.validate_email_address(self.email.strip(), throw=True)
        if (self.payment_terms_days or 0) < 0:
            frappe.throw(_("Payment terms cannot be negative."))
