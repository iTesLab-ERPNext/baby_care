frappe.ui.form.on("Nursery Purchase", {
	setup(frm) {
		frm.set_query("supplier", () => ({ filters: { is_active: 1 } }));
		frm.set_query("product", "items", () => ({ filters: { is_active: 1 } }));
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.currency)
			frappe.db.get_single_value("Nursery Settings", "default_currency").then((c) => c && frm.set_value("currency", c));
	},
	refresh(frm) {
		const colors = { Draft: "red", Unpaid: "orange", "Partly Paid": "yellow", Paid: "green", Overdue: "red", Cancelled: "gray" };
		if (frm.doc.status) frm.page.set_indicator(__(frm.doc.status), colors[frm.doc.status] || "gray");
		if (frm.doc.docstatus === 1 && flt(frm.doc.outstanding_amount) > 0 && frm.perm[0] && frm.perm[0].submit) {
			frm.add_custom_button(__("Record Payment"), () => {
				const d = new frappe.ui.Dialog({
					title: __("Record Payment"),
					fields: [
						{ fieldname: "amount", fieldtype: "Currency", label: __("Amount"), options: "currency", default: frm.doc.outstanding_amount, reqd: 1 },
						{ fieldname: "payment_date", fieldtype: "Date", label: __("Date"), default: frappe.datetime.get_today(), reqd: 1 },
						{ fieldname: "mode_of_payment", fieldtype: "Select", label: __("Mode"), options: "Cash\nBank Transfer\nCheque\nCard\nOther", default: "Cash" },
						{ fieldname: "reference", fieldtype: "Data", label: __("Reference") },
					],
					primary_action_label: __("Save"),
					primary_action(v) {
						frm.call("record_payment", v).then(() => {
							d.hide();
							frm.reload_doc();
						});
					},
				});
				d.show();
			}, null, "primary");
		}
		if (!frm.is_new() && frm.doc.supplier && frappe.model.can_read("Nursery Purchase"))
			frm.add_custom_button(__("Supplier Purchases"), () => frappe.set_route("List", "Nursery Purchase", { supplier: frm.doc.supplier }), __("View"));
	},
	supplier(frm) {
		if (!frm.doc.supplier) return;
		frappe.db.get_value("Nursery Supplier", frm.doc.supplier, ["category", "payment_terms_days"]).then(({ message: s }) => {
			if (s && s.category && !frm.doc.category) frm.set_value("category", s.category);
			if (s && frm.doc.purchase_date) frm.set_value("due_date", frappe.datetime.add_days(frm.doc.purchase_date, s.payment_terms_days || 0));
		});
	},
	discount_amount: (frm) => calc(frm),
	tax_rate: (frm) => calc(frm),
});

frappe.ui.form.on("Nursery Purchase Item", {
	product(frm, cdt, cdn) {
		const r = locals[cdt][cdn];
		if (!r.product) return;
		frappe.db.get_value("Nursery Product", r.product, ["product_name", "category", "unit", "last_price"]).then(({ message: p }) => {
			frappe.model.set_value(cdt, cdn, { description: p.product_name, category: p.category, unit: p.unit, rate: r.rate || p.last_price || 0 });
		});
	},
	qty: (frm, cdt, cdn) => line(frm, cdt, cdn),
	rate: (frm, cdt, cdn) => line(frm, cdt, cdn),
	items_remove: (frm) => calc(frm),
});

function line(frm, cdt, cdn) {
	const r = locals[cdt][cdn];
	frappe.model.set_value(cdt, cdn, "amount", flt(r.qty || 1) * flt(r.rate));
	calc(frm);
}

function calc(frm) {
	const total = (frm.doc.items || []).reduce((s, r) => s + flt(r.amount), 0);
	const net = total - flt(frm.doc.discount_amount);
	const tax = flt((net * flt(frm.doc.tax_rate)) / 100, 3);
	frm.set_value({ total, tax_amount: tax, grand_total: net + tax, outstanding_amount: net + tax });
}
