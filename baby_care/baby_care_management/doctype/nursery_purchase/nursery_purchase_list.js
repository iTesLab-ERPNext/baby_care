frappe.listview_settings["Nursery Purchase"] = {
	add_fields: ["status", "outstanding_amount", "grand_total", "currency"],
	get_indicator(doc) {
		const colors = { Draft: "red", Unpaid: "orange", "Partly Paid": "yellow", Paid: "green", Overdue: "red", Cancelled: "gray" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
	onload(list) {
		if (frappe.model.can_read("Nursery Purchase"))
			list.page.add_inner_button(__("Purchase Analysis"), () => frappe.set_route("query-report", "Nursery Purchase Analysis"));
	},
};
