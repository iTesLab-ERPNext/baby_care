frappe.query_reports["Teacher Attendance Summary"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.month_end(), reqd: 1 },
		{ fieldname: "teacher", label: __("Teacher"), fieldtype: "Link", options: "Teacher Profile" },
	],
};
