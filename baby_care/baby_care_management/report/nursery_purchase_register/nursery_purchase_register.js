frappe.query_reports["Nursery Purchase Register"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.month_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.month_end(), reqd: 1 },
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Nursery Supplier" },
		{
			fieldname: "category",
			label: __("Category"),
			fieldtype: "Select",
			options: ["", "Food & Groceries", "Hygiene & Cleaning", "Educational Materials & Toys", "Office Supplies", "Medical Supplies", "Equipment", "Maintenance & Repairs", "Utilities", "Services", "Other"].join("\n"),
		},
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nUnpaid\nPartly Paid\nPaid\nOverdue" },
	],
	onload(report) {
		// Opened from a supplier: the supplier arrives through the route after the
		// first run, and a Link that shows a title does not re-run the report.
		setTimeout(() => {
			if (report.get_filter_value("supplier")) report.refresh();
		}, 700);
	},
};
