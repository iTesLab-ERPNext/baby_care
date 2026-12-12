frappe.listview_settings["Child"] = {
	add_fields: ["enrollment_status"],
	get_indicator(doc) {
		const colors = { Active: "green", Pending: "orange", Suspended: "red", Withdrawn: "gray", Graduated: "blue" };
		return [__(doc.enrollment_status), colors[doc.enrollment_status] || "gray", "enrollment_status,=," + doc.enrollment_status];
	},
	onload(list) {
		// ID cards with QR code: the selected children, or every child of the current filters (e.g. one class)
		list.page.add_inner_button(__("Print ID Cards"), async () => {
			let names = list.get_checked_items(true);
			if (!names.length) {
				const rows = await frappe.db.get_list("Child", { filters: list.get_filters_for_args(), fields: ["name"], limit: 500, order_by: "full_name asc" });
				names = rows.map((r) => r.name);
			}
			if (!names.length) return frappe.msgprint(__("No child to print."));
			const args = { doctype: "Child", name: JSON.stringify(names), format: "Child ID Card", no_letterhead: 1 };
			window.open(frappe.urllib.get_full_url("/api/method/frappe.utils.print_format.download_multi_pdf?" + new URLSearchParams(args).toString()));
		});
	},
};
