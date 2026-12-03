import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, today

from baby_care.baby_care_management.utils import hr


class TeacherSalarySlip(Document):
    def validate(self):
        start, end, month = hr.period_of(self.start_date)
        if getdate(self.end_date) < getdate(self.start_date):
            frappe.throw(_("End date cannot be before start date."))
        if getdate(self.end_date) > end:
            frappe.throw(_("A salary slip covers one calendar month ({0} to {1}).").format(start, end))
        self.payroll_month = month
        self.currency = self.currency or hr.currency()
        other = frappe.db.get_value("Teacher Salary Slip", {"teacher": self.teacher, "payroll_month": month, "docstatus": ("<", 2),
                                                            "name": ("!=", self.name)}, "name")
        if other:
            frappe.throw(_("{0} already has a salary slip for {1} ({2}).").format(self.teacher_name or self.teacher, month, other),
                         title=_("Duplicate"))
        if self.is_new() or self.flags.refresh_attendance:
            hr.fill_from_attendance(self)
        hr.calculate_slip(self)
        self.status = "Draft"

    def on_submit(self):
        self.db_set("status", "Submitted")

    def on_cancel(self):
        self.db_set("status", "Cancelled")

    @frappe.whitelist()
    def refresh_attendance(self):
        """Re-read the month's attendance (draft only)."""
        if self.docstatus != 0:
            frappe.throw(_("Only a draft salary slip can be updated."))
        self.flags.refresh_attendance = True
        self.save()
        return self.as_dict()

    @frappe.whitelist()
    def mark_paid(self, payment_date=None, payment_mode=None, payment_reference=None):
        if self.docstatus != 1:
            frappe.throw(_("Submit the salary slip first."))
        if self.status == "Paid":
            frappe.throw(_("This salary slip is already paid."))
        frappe.has_permission("Teacher Salary Slip", "submit", self.name, throw=True)
        self.db_set({"status": "Paid", "payment_date": payment_date or today(),
                     "payment_mode": payment_mode or self.payment_mode, "payment_reference": payment_reference})
        return self.status
