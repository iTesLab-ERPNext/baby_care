frappe.listview_settings["Teacher Attendance"] = {
	add_fields: ["status", "late_minutes"],
	get_indicator(doc) {
		const colors = { Present: "green", Late: "orange", "Half Day": "yellow", Absent: "red", "On Leave": "blue" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
	onload(list) {
		if (!frappe.model.can_create("Teacher Attendance")) return;
		list.page.add_inner_button(__("Mark Attendance for a Day"), () => baby_care_mark_day(list), null, "primary");
	},
};

function baby_care_mark_day(list, date) {
	date = date || frappe.datetime.get_today();
	frappe.call("baby_care.baby_care_management.utils.hr.day_sheet", { date }).then(({ message: rows }) => {
		if (!rows.length) {
			frappe.msgprint(__("No active teacher. Add teachers first (Teacher Profile)."));
			return;
		}
		const d = new frappe.ui.Dialog({
			title: __("Teacher Attendance"),
			size: "large",
			fields: [
				{ fieldname: "date", fieldtype: "Date", label: __("Date"), default: date, reqd: 1,
				  change() { const v = d.get_value("date"); if (v && v !== date) { d.hide(); baby_care_mark_day(list, v); } } },
				{ fieldname: "all_present", fieldtype: "Button", label: __("Everyone Present") },
				{
					fieldname: "rows",
					fieldtype: "Table",
					label: __("Teachers"),
					cannot_add_rows: true,
					cannot_delete_rows: true,
					in_place_edit: true,
					data: rows,
					fields: [
						{ fieldname: "teacher", fieldtype: "Link", options: "Teacher Profile", label: __("Teacher"), read_only: 1, hidden: 1 },
						{ fieldname: "teacher_name", fieldtype: "Data", label: __("Teacher"), read_only: 1, in_list_view: 1, columns: 3 },
						{ fieldname: "status", fieldtype: "Select", label: __("Status"), in_list_view: 1, columns: 2,
						  options: ["Present", "Late", "Half Day", "Absent", "On Leave"].join("\n") },
						{ fieldname: "check_in", fieldtype: "Time", label: __("Check-in"), in_list_view: 1, columns: 2 },
						{ fieldname: "check_out", fieldtype: "Time", label: __("Check-out"), in_list_view: 1, columns: 2 },
						{ fieldname: "leave_type", fieldtype: "Select", label: __("Leave Type"), in_list_view: 1, columns: 1,
						  options: ["", "Paid Leave", "Sick Leave", "Unpaid Leave"].join("\n") },
					],
				},
				{ fieldname: "help", fieldtype: "HTML", options: `<p class="text-muted small">${__("Late is set automatically from the check-in time. Saving again updates the day.")}</p>` },
			],
			primary_action_label: __("Save"),
			primary_action(values) {
				frappe
					.call({ method: "baby_care.baby_care_management.utils.hr.mark_attendance", args: { date: values.date, rows: values.rows }, freeze: true })
					.then(({ message }) => {
						d.hide();
						frappe.show_alert({ message: __("{0} attendance records saved", [message.saved]), indicator: "green" });
						list.refresh();
					});
			},
		});
		d.fields_dict.all_present.$input.on("click", () => {
			d.fields_dict.rows.df.data.forEach((r) => { if (r.status !== "On Leave") r.status = "Present"; });
			d.fields_dict.rows.grid.refresh();
		});
		d.show();
	});
}
