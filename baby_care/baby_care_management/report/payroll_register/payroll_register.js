frappe.query_reports["Payroll Register"] = {
	filters: [
		{
			fieldname: "payroll_month",
			label: __("Month (YYYY-MM)"),
			fieldtype: "Data",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -1).slice(0, 7),
			reqd: 1,
		},
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nSubmitted\nPaid" },
		{ fieldname: "include_drafts", label: __("Include Drafts"), fieldtype: "Check" },
	],
};
