frappe.ui.form.on("Child", {
	refresh(frm) {
		const colors = { Active: "green", Pending: "orange", Suspended: "red", Withdrawn: "gray", Graduated: "blue" };
		if (frm.doc.enrollment_status) frm.page.set_indicator(__(frm.doc.enrollment_status), colors[frm.doc.enrollment_status] || "gray");
		if (frm.is_new()) return;

		const view = (label, doctype, filters) =>
			frappe.model.can_read(doctype) && frm.add_custom_button(__(label), () => frappe.set_route("List", doctype, filters), __("View"));
		view("Medical Record", "Medical Record", { child: frm.doc.name });
		view("Health Incidents", "Health Incident", { child: frm.doc.name });
		view("Attendance", "Child Attendance", { child: frm.doc.name });
		view("Documents", "Child Document", { child: frm.doc.name });
		view("Subscriptions", "Child Subscription", { child: frm.doc.name });
		view("Meal Plans", "Child Meal Plan", { child: frm.doc.name });
		view("Services", "Child Service Assignment", { child: frm.doc.name });

		const create = (label, doctype, extra) =>
			frappe.model.can_create(doctype) &&
			frm.add_custom_button(__(label), () => frappe.new_doc(doctype, Object.assign({ child: frm.doc.name }, extra || {})), __("Create"));
		const primary = (frm.doc.parents || []).find((p) => p.is_primary) || (frm.doc.parents || [])[0];
		create("Subscription", "Child Subscription", { parent_profile: primary ? primary.parent_profile : "" });
		create("Attendance", "Child Attendance");
		create("Health Incident", "Health Incident");
		create("Document", "Child Document", { document_for: "Child" });
		create("Meal Plan", "Child Meal Plan");
		create("Transportation", "Child Transportation");

		render_qr(frm);
		frm.add_custom_button(__("Print ID Card"), () => {
			window.open(frappe.urllib.get_full_url(`/printview?doctype=Child&name=${encodeURIComponent(frm.doc.name)}&format=Child%20ID%20Card&no_letterhead=1&trigger_print=1`));
		}, __("QR Code"));
		frm.add_custom_button(__("Download QR Code"), () => download_qr(frm), __("QR Code"));

		frm.call("get_profile_summary").then((r) => {
			const s = r.message || {};
			(s.alerts || []).forEach((a) => frm.dashboard.add_comment(a, "red", true));
			if ((s.attendance || []).length) {
				const rows = s.attendance
					.map((a) => `<tr><td>${frappe.datetime.str_to_user(a.attendance_date)}</td><td>${__(a.status || "")}</td><td>${a.check_in_time || ""}</td><td>${a.check_out_time || ""}</td></tr>`)
					.join("");
				frm.dashboard.add_section(
					`<table class="table table-sm table-bordered"><thead><tr><th>${__("Date")}</th><th>${__("Status")}</th><th>${__("In")}</th><th>${__("Out")}</th></tr></thead><tbody>${rows}</tbody></table>`,
					__("Recent Attendance")
				);
			}
		});
	},
	setup(frm) {
		frm.set_query("assigned_teacher", () => ({ filters: { employment_status: "Active" } }));
		frm.set_query("nursery_class", () => ({ filters: { status: "Active" } }));
	},
	first_name: (frm) => set_full_name(frm),
	last_name: (frm) => set_full_name(frm),
});

function set_full_name(frm) {
	frm.set_value("full_name", `${frm.doc.first_name || ""} ${frm.doc.last_name || ""}`.trim());
}

function render_qr(frm) {
	const field = frm.get_field("qr_code_html");
	if (!field) return;
	if (frm.is_new()) {
		field.$wrapper.html(`<div class="text-muted small">${__("The QR code appears once the child is saved.")}</div>`);
		return;
	}
	frappe.call("baby_care.baby_care_management.utils.qr.get_child_qr", { child: frm.doc.name }).then(({ message: q }) => {
		if (!q) return;
		frm._qr = q;
		const text = frappe.utils.escape_html(q.text).replace(/\n/g, "<br>");
		field.$wrapper.html(`
			<div style="display:flex;gap:24px;align-items:flex-start;flex-wrap:wrap">
				<img src="${q.image}" alt="QR" style="width:180px;height:180px;image-rendering:pixelated;border:1px solid var(--border-color);border-radius:8px">
				<div style="flex:1;min-width:240px">
					<div class="text-muted small" style="margin-bottom:6px">${__("Content of the QR code (readable by any phone camera):")}</div>
					<div class="small" style="line-height:1.6">${text}</div>
					<div style="margin-top:10px;display:flex;gap:8px">
						<button class="btn btn-xs btn-default bc-qr-dl">${__("Download QR Code")}</button>
						<button class="btn btn-xs btn-default bc-qr-print">${__("Print ID Card")}</button>
					</div>
				</div>
			</div>`);
		field.$wrapper.find(".bc-qr-dl").on("click", () => download_qr(frm));
		field.$wrapper.find(".bc-qr-print").on("click", () =>
			window.open(frappe.urllib.get_full_url(`/printview?doctype=Child&name=${encodeURIComponent(frm.doc.name)}&format=Child%20ID%20Card&no_letterhead=1&trigger_print=1`))
		);
	});
}

function download_qr(frm) {
	const go = (q) => {
		const a = document.createElement("a");
		a.href = q.image;
		a.download = `QR-${frm.doc.name}.png`;
		document.body.appendChild(a);
		a.click();
		a.remove();
	};
	if (frm._qr) return go(frm._qr);
	frappe.call("baby_care.baby_care_management.utils.qr.get_child_qr", { child: frm.doc.name, scale: 10 }).then(({ message }) => message && go(message));
}
