frappe.query_reports["Nursery Purchase Analysis"] = {
	filters: [
		{ fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.year_start(), reqd: 1 },
		{ fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Supplier\nCategory\nMonth\nProduct", default: "Supplier", reqd: 1 },
		{ fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Nursery Supplier" },
		{
			fieldname: "category",
			label: __("Category"),
			fieldtype: "Select",
			options: ["", "Food & Groceries", "Hygiene & Cleaning", "Educational Materials & Toys", "Office Supplies", "Medical Supplies", "Equipment", "Maintenance & Repairs", "Utilities", "Services", "Other"].join("\n"),
		},
	],
	onload(report) {
		// Opened from a supplier: the supplier arrives through the route after the
		// first run, and a Link that shows a title does not re-run the report.
		setTimeout(() => {
			if (report.get_filter_value("supplier")) report.refresh();
		}, 700);
	},
};
