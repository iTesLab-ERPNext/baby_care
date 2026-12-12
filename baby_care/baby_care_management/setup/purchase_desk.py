"""
Purchases desk: the "Nursery Purchases" workspace (shown as "Purchases" under
Baby Care Management in the sidebar), its number cards, charts and the
"Purchases Dashboard". Built by desk.sync_desk on install / migrate.
"""
import json

import frappe

from baby_care.baby_care_management.setup import desk

WORKSPACE = "Nursery Purchases"
TITLE = "Purchases"
DASHBOARD = "Purchases Dashboard"
ROLES = ["System Manager", "Nursery Administrator", "Nursery Accountant", "Nursery Receptionist"]

# label, method, color
NUMBER_CARDS = [
    ("Purchases This Month", "purchases_this_month", "#0442A0"),
    ("Purchases This Year", "purchases_this_year", "#5E64FF"),
    ("To Pay to Suppliers", "supplier_outstanding", "#FF8D25"),
    ("Overdue Purchases", "overdue_purchases", "#E24C4C"),
    ("Active Suppliers", "active_suppliers", "#29CD42"),
]
MONEY_CARDS = {"Purchases This Month", "Purchases This Year", "To Pay to Suppliers"}

CHARTS = [
    {
        "chart_name": "Monthly Purchases",
        "chart_type": "Sum",
        "document_type": "Nursery Purchase",
        "based_on": "purchase_date",
        "value_based_on": "grand_total",
        "timeseries": 1,
        "timespan": "Last Year",
        "time_interval": "Monthly",
        "type": "Bar",
        "filters_json": json.dumps([["Nursery Purchase", "docstatus", "=", 1, False]]),
        "color": "#0442A0",
    },
    {
        "chart_name": "Purchases by Supplier",
        "chart_type": "Group By",
        "document_type": "Nursery Purchase",
        "group_by_type": "Sum",
        "group_by_based_on": "supplier_name",
        "aggregate_function_based_on": "grand_total",
        "number_of_groups": 8,
        "type": "Bar",
        "filters_json": json.dumps([["Nursery Purchase", "docstatus", "=", 1, False]]),
        "color": "#E8222C",
    },
    {
        "chart_name": "Purchases by Category",
        "chart_type": "Group By",
        "document_type": "Nursery Purchase",
        "group_by_type": "Sum",
        "group_by_based_on": "category",
        "aggregate_function_based_on": "grand_total",
        "number_of_groups": 10,
        "type": "Donut",
        "filters_json": json.dumps([["Nursery Purchase", "docstatus", "=", 1, False]]),
    },
]
MONEY_CHARTS = {c["chart_name"] for c in CHARTS}

D, R = "DocType", "Report"
SHORTCUTS = [
    ("New Purchase", "Nursery Purchase", "New"),
    ("Purchases", "Nursery Purchase", D),
    ("Suppliers", "Nursery Supplier", D),
    ("Products", "Nursery Product", D),
    ("Purchase Register", "Nursery Purchase Register", R),
    ("Purchase Analysis", "Nursery Purchase Analysis", R),
    ("Purchases Dashboard", DASHBOARD, "Dashboard"),
]
SECTIONS = [
    ("Purchasing", [("Purchases", "Nursery Purchase", D), ("Suppliers", "Nursery Supplier", D), ("Products", "Nursery Product", D)]),
    ("Purchase Reports", [("Purchase Register", "Nursery Purchase Register", R), ("Purchase Analysis", "Nursery Purchase Analysis", R)]),
]


def sync():
    for label, method, color in NUMBER_CARDS:
        desk.ensure_number_card(label, method, color)
    for chart in CHARTS:
        desk.ensure_chart(chart)
    currency = desk._company_currency()
    for label, _m, _c in NUMBER_CARDS:
        if frappe.db.exists("Number Card", label):
            frappe.db.set_value("Number Card", label, "currency", currency if label in MONEY_CARDS else None, update_modified=False)
    for name in MONEY_CHARTS:
        if frappe.db.exists("Dashboard Chart", name):
            frappe.db.set_value("Dashboard Chart", name, "currency", currency, update_modified=False)
    ensure_dashboard()
    build_workspace()


def remove():
    for dt, names in (("Workspace", [WORKSPACE]), ("Dashboard", [DASHBOARD]),
                      ("Dashboard Chart", [c["chart_name"] for c in CHARTS]), ("Number Card", [c[0] for c in NUMBER_CARDS])):
        for name in names:
            if frappe.db.exists(dt, name):
                frappe.delete_doc(dt, name, ignore_permissions=True, force=True)


def ensure_dashboard():
    if frappe.db.exists("Dashboard", DASHBOARD):
        return
    frappe.get_doc({
        "doctype": "Dashboard",
        "dashboard_name": DASHBOARD,
        "is_standard": 0,
        "module": desk.MODULE,
        "cards": [{"card": c[0]} for c in NUMBER_CARDS if frappe.db.exists("Number Card", c[0])],
        "charts": [{"chart": c["chart_name"], "width": "Full" if c["chart_name"] == "Monthly Purchases" else "Half"}
                   for c in CHARTS if frappe.db.exists("Dashboard Chart", c["chart_name"])],
    }).insert(ignore_permissions=True)


def build_workspace():
    links, card_names = [], []
    for title, items in SECTIONS:
        rows = []
        for label, link_to, link_type in items:
            if not desk._target_exists(link_to, link_type):
                continue
            row = {"type": "Link", "label": label, "link_type": link_type, "link_to": link_to, "onboard": 0, "hidden": 0}
            if link_type == R:
                meta = desk._report_meta(link_to)
                row["is_query_report"] = 1
                row["report_ref_doctype"] = meta.get("ref_doctype")
            rows.append(row)
        if rows:
            links.append({"type": "Card Break", "label": title, "link_count": len(rows), "hidden": 0})
            links.extend(rows)
            card_names.append(title)

    shortcuts = []
    for label, link_to, t in SHORTCUTS:
        if t == "New":
            if desk._target_exists(link_to, D):
                shortcuts.append({"type": "URL", "label": label, "url": "/app/nursery-purchase/new", "color": "Blue"})
        elif desk._target_exists(link_to, t):
            shortcuts.append({"type": t, "label": label, "link_to": link_to, **({"doc_view": "List"} if t == D else {})})
    cards = [c[0] for c in NUMBER_CARDS if frappe.db.exists("Number Card", c[0])]
    charts = [c["chart_name"] for c in CHARTS if frappe.db.exists("Dashboard Chart", c["chart_name"])]

    content = [desk._header(TITLE)]
    content += [desk._block("number_card", {"number_card_name": c, "col": 4 if i < 3 else 6}) for i, c in enumerate(cards)]
    content += [desk._block("spacer", {"col": 12}), desk._header("Quick Access")]
    content += [desk._block("shortcut", {"shortcut_name": s["label"], "col": 3}) for s in shortcuts]
    content += [desk._block("spacer", {"col": 12})]
    content += [desk._block("chart", {"chart_name": c, "col": 12 if c == "Monthly Purchases" else 6}) for c in charts]
    content += [desk._block("spacer", {"col": 12}), desk._header("Reports & Lists")]
    content += [desk._block("card", {"card_name": c, "col": 6}) for c in card_names]

    if frappe.db.exists("Workspace", WORKSPACE):
        frappe.delete_doc("Workspace", WORKSPACE, ignore_permissions=True, force=True)
    ws = frappe.get_doc({
        "doctype": "Workspace",
        "name": WORKSPACE,
        "label": WORKSPACE,
        "title": TITLE,
        "module": desk.MODULE,
        "icon": "sell",
        "indicator_color": "blue",
        "public": 1,
        "is_hidden": 0,
        "hide_custom": 0,
        "parent_page": desk.WORKSPACE,
        "sequence_id": 31,
        "content": json.dumps(content),
        "links": links,
        "shortcuts": shortcuts,
        "number_cards": [{"number_card_name": c, "label": c} for c in cards],
        "charts": [{"chart_name": c, "label": c} for c in charts],
        "roles": [{"role": r} for r in ROLES if frappe.db.exists("Role", r)],
    })
    if ws.meta.has_field("type"):  # Frappe v16
        ws.type = "Workspace"
    ws.insert(ignore_permissions=True)
    return ws.name
