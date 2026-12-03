frappe.ui.form.on("Teacher Salary Slip", {
	setup(frm) {
		frm.set_query("teacher", () => ({ filters: { employment_status: ["in", ["Active", "On Leave"]] } }));
	},
	refresh(frm) {
		const colors = { Draft: "red", Submitted: "blue", Paid: "green", Cancelled: "gray" };
		frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status] || "gray");
		if (frm.doc.docstatus === 1 && frm.doc.status !== "Paid" && frm.perm[0] && frm.perm[0].submit) {
			frm.add_custom_button(__("Mark as Paid"), () => {
				const d = new frappe.ui.Dialog({
					title: __("Mark as Paid"),
					fields: [
						{ fieldname: "payment_date", fieldtype: "Date", label: __("Paid On"), default: frappe.datetime.get_today(), reqd: 1 },
						{ fieldname: "payment_mode", fieldtype: "Select", label: __("Payment Mode"), options: "Bank Transfer\nCash\nCheque", default: frm.doc.payment_mode },
						{ fieldname: "payment_reference", fieldtype: "Data", label: __("Payment Reference") },
					],
					primary_action_label: __("Save"),
					primary_action(v) {
						frm.call("mark_paid", v).then(() => {
							d.hide();
							frm.reload_doc();
						});
					},
				});
				d.show();
			}, null, "primary");
		}
		if (frm.doc.teacher && frm.doc.start_date && frappe.model.can_read("Teacher Attendance"))
			frm.add_custom_button(__("Attendance of the Month"), () =>
				frappe.set_route("List", "Teacher Attendance", { teacher: frm.doc.teacher, attendance_date: ["between", [frm.doc.start_date, frm.doc.end_date]] }));
	},
	get_attendance(frm) {
		if (frm.is_new()) return frm.save();
		frm.call("refresh_attendance").then(() => frm.reload_doc());
	},
	teacher(frm) {
		if (!frm.doc.teacher) return;
		frappe.db.get_value("Teacher Profile", frm.doc.teacher, ["base_salary", "payment_mode"]).then(({ message: t }) => {
			if (t && t.base_salary) frm.set_value("base_salary", t.base_salary);
			if (t && t.payment_mode) frm.set_value("payment_mode", t.payment_mode);
		});
	},
	start_date(frm) {
		if (!frm.doc.start_date) return;
		const start = frappe.datetime.month_start(frm.doc.start_date);
		if (start !== frm.doc.start_date) frm.set_value("start_date", start);
		frm.set_value("end_date", frappe.datetime.month_end(start));
	},
	onload(frm) {
		if (!frm.is_new()) return;
		frappe.db.get_doc("Nursery Settings").then((s) => {
			if (!frm.doc.working_days) frm.set_value("working_days", s.hr_working_days || 26);
			if (!frm.doc.social_security_rate && s.hr_social_security_rate) frm.set_value("social_security_rate", s.hr_social_security_rate);
			if (!frm.doc.currency && s.default_currency) frm.set_value("currency", s.default_currency);
		});
		if (!frm.doc.start_date) frm.set_value("start_date", frappe.datetime.month_start(frappe.datetime.add_months(frappe.datetime.get_today(), -1)));
	},
	base_salary: (frm) => calc(frm),
	working_days: (frm) => calc(frm),
	unpaid_days: (frm) => calc(frm),
	social_security_rate: (frm) => calc(frm),
});

frappe.ui.form.on("Teacher Salary Component", {
	amount: (frm) => calc(frm),
	earnings_remove: (frm) => calc(frm),
	deductions_remove: (frm) => calc(frm),
});

function calc(frm) {
	const sum = (rows) => (rows || []).reduce((s, r) => s + flt(r.amount), 0);
	const base = flt(frm.doc.base_salary);
	const gross = base + sum(frm.doc.earnings);
	const absence = flt(frm.doc.working_days) ? flt((base / flt(frm.doc.working_days)) * flt(frm.doc.unpaid_days), 3) : 0;
	const social = flt(((gross - absence) * flt(frm.doc.social_security_rate)) / 100, 3);
	const total = absence + social + sum(frm.doc.deductions);
	frm.set_value({ gross_pay: gross, absence_deduction: absence, social_security: social, total_deductions: total, net_pay: gross - total });
}
