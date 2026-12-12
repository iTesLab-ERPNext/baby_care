import frappe
from frappe import _
from frappe.model.document import Document


class NurseryProduct(Document):
    def validate(self):
        self.product_name = (self.product_name or "").strip()
        other = frappe.db.get_value("Nursery Product", {"product_name": self.product_name, "name": ("!=", self.name)}, "name")
        if other:
            frappe.throw(_("A product named {0} already exists ({1}).").format(self.product_name, other))
