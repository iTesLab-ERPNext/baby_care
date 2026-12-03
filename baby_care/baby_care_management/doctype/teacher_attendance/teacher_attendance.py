import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, today

from baby_care.baby_care_management.utils import hr


class TeacherAttendance(Document):
    def _set_defaults(self):
        # Frappe fills every empty Time field with the current time on insert;
        # an attendance only has the times that were really entered.
        given = {f: self.get(f) for f in ("check_in", "check_out")}
        super()._set_defaults()
        for f, v in given.items():
            if not v:
                self.set(f, None)

    def validate(self):
        if getdate(self.attendance_date) > getdate(today()):
            frappe.throw(_("Attendance cannot be recorded for a future date."))
        other = frappe.db.get_value("Teacher Attendance", {"teacher": self.teacher, "attendance_date": self.attendance_date,
                                                           "name": ("!=", self.name)}, "name")
        if other:
            frappe.throw(_("{0} already has an attendance for {1} ({2}).").format(self.teacher_name or self.teacher,
                         frappe.format(self.attendance_date, "Date"), other), title=_("Duplicate"))
        locked = frappe.db.get_value("Teacher Salary Slip", {"teacher": self.teacher, "docstatus": 1,
                                                            "start_date": ("<=", self.attendance_date),
                                                            "end_date": (">=", self.attendance_date)}, "name")
        if locked:
            frappe.throw(_("Salary slip {0} is already submitted for this month. Cancel it to change attendance.").format(locked))
        hr.compute_attendance(self)

    def on_trash(self):
        locked = frappe.db.get_value("Teacher Salary Slip", {"teacher": self.teacher, "docstatus": 1,
                                                            "start_date": ("<=", self.attendance_date),
                                                            "end_date": (">=", self.attendance_date)}, "name")
        if locked:
            frappe.throw(_("Salary slip {0} is already submitted for this month.").format(locked))
