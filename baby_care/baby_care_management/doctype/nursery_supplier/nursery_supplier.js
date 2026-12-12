frappe.ui.form.on("Nursery Supplier", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (frappe.model.can_create("Nursery Purchase"))
			frm.add_custom_button(__("New Purchase"), () => frappe.new_doc("Nursery Purchase", { supplier: frm.doc.name, category: frm.doc.category }), null, "primary");
		if (frappe.model.can_read("Nursery Purchase")) {
			frm.add_custom_button(__("Purchases"), () => frappe.set_route("List", "Nursery Purchase", { supplier: frm.doc.name }), __("View"));
			frm.add_custom_button(__("Purchase Analysis"), () => frappe.set_route("query-report", "Nursery Purchase Analysis", { supplier: frm.doc.name }), __("View"));
			frappe.call("baby_care.baby_care_management.utils.purchase.supplier_summary", { supplier: frm.doc.name }).then(({ message: s }) => {
				if (!s || !s.count) return;
				const m = (v) => format_currency(v, s.currency);
				frm.dashboard.add_indicator(__("Purchases: {0}", [s.count]), "blue");
				frm.dashboard.add_indicator(__("This year: {0}", [m(s.this_year)]), "blue");
				frm.dashboard.add_indicator(__("To pay: {0}", [m(s.outstanding)]), s.outstanding > 0 ? (s.overdue > 0 ? "red" : "orange") : "green");
			});
		}
	},
});
