frappe.listview_settings["Teacher Salary Slip"] = {
	add_fields: ["status", "net_pay", "currency"],
	get_indicator(doc) {
		const colors = { Draft: "red", Submitted: "blue", Paid: "green", Cancelled: "gray" };
		return [__(doc.status), colors[doc.status] || "gray", "status,=," + doc.status];
	},
	onload(list) {
		if (!frappe.model.can_create("Teacher Salary Slip")) return;
		list.page.add_inner_button(__("Generate for a Month"), () => {
			const last = frappe.datetime.month_start(frappe.datetime.add_months(frappe.datetime.get_today(), -1));
			frappe.prompt(
				[{ fieldname: "month_start", fieldtype: "Date", label: __("Any day of the month"), default: last, reqd: 1 }],
				(v) =>
					frappe
						.call({ method: "baby_care.baby_care_management.utils.hr.generate_slips", args: { month_start: v.month_start }, freeze: true })
						.then(({ message: r }) => {
							let html = `<p>${__("{0} draft salary slips created for {1}.", [r.created.length, r.month])}</p>`;
							if (r.skipped.length) html += `<ul>${r.skipped.map((s) => `<li>${frappe.utils.escape_html(s)}</li>`).join("")}</ul>`;
							frappe.msgprint({ title: __("Salary Slips"), message: html, indicator: r.created.length ? "green" : "orange" });
							list.refresh();
						}),
				__("Generate Salary Slips"),
				__("Generate")
			);
		}, null, "primary");
	},
};
