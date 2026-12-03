frappe.ui.form.on("Teacher Attendance", {
	onload(frm) {
		// a new form gets "now" in every time field: keep it as the arrival, not as the departure
		if (frm.is_new() && frm.doc.check_out && !frappe.route_options) frm.set_value("check_out", null);
	},
	status(frm) {
		if (["Absent", "On Leave"].includes(frm.doc.status)) frm.set_value({ check_in: null, check_out: null });
	},
	refresh(frm) {
		const colors = { Present: "green", Late: "orange", "Half Day": "yellow", Absent: "red", "On Leave": "blue" };
		if (!frm.is_new()) frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status] || "gray");
	},
});
