from . import __version__ as app_version  # noqa: F401

app_name = "baby_care"
app_title = "Baby Care Management"
app_publisher = "Baby Care"
app_description = "Nursery, Daycare & Childcare Management on the Frappe Framework (v15/v16)"
app_email = "admin@babycare.example"
app_license = "MIT"

required_apps = ["frappe"]

# Apps screen (/apps) and, on Frappe v16, the desktop icon grid
add_to_apps_screen = [
    {
        "name": "baby_care",
        "logo": "/assets/baby_care/images/baby_care_logo.svg",
        "title": "Baby Care",
        "route": "/app/baby-care-management",
        "has_permission": "baby_care.baby_care_management.utils.permissions.has_app_permission",
    }
]

# ── Install / migrate ────────────────────────────────────────────────────────
# after_install + after_migrate create the roles and master data and rebuild the
# desk assets (workspace, dashboard, number cards, charts). Each step is
# idempotent and never overwrites records an administrator has customised.
after_install = "baby_care.baby_care_management.setup.install.after_install"
after_migrate = "baby_care.baby_care_management.setup.install.after_migrate"
before_uninstall = "baby_care.baby_care_management.setup.install.before_uninstall"

# ── Fixtures (exported with `bench export-fixtures`) ─────────────────────────
fixtures = [
    {
        "dt": "Role",
        "filters": [["name", "in", [
            "Nursery Administrator", "Nursery Accountant",
            "Nursery Teacher", "Nursery Medical Staff", "Nursery Receptionist", "Nursery Parent",
        ]]],
    },
]

# ── DocType events ───────────────────────────────────────────────────────────
doc_events = {
    # Parent App: automatic logins when a child is saved
    "Child": {
        "on_update": "baby_care.baby_care_management.utils.parent_access.child_on_update",
    },
    # Parent App: push notifications
    "Child Attendance": {
        "on_update": "baby_care.baby_care_management.utils.push.on_attendance_update",
    },
    "Health Incident": {
        "after_insert": "baby_care.baby_care_management.utils.push.on_incident_insert",
    },
    "Nursery Invoice": {
        "on_submit": "baby_care.baby_care_management.utils.push.on_invoice_submit",
    },
    "Nursery Payment": {
        "on_submit": "baby_care.baby_care_management.utils.push.on_payment_submit",
    },
}

# ── Scheduled tasks ──────────────────────────────────────────────────────────
scheduler_events = {
    "daily": [
        "baby_care.baby_care_management.utils.scheduler.daily_tasks",
        "baby_care.baby_care_management.utils.scheduler.generate_due_invoices",
    ],
}

# ── Boot session ─────────────────────────────────────────────────────────────
boot_session = "baby_care.baby_care_management.utils.boot.boot_session"

# ── Row-level permissions (server side) ──────────────────────────────────────
_perm = "baby_care.baby_care_management.utils.permissions."

permission_query_conditions = {
    "Child": _perm + "get_child_access_conditions",
    "Child Attendance": _perm + "get_attendance_conditions",
    "Child Meal Plan": _perm + "get_child_meal_plan_conditions",
    "Child Transportation": _perm + "get_child_transportation_conditions",
    "Child Service Assignment": _perm + "get_child_service_conditions",
    "Medical Record": _perm + "get_medical_record_access_conditions",
    "Health Incident": _perm + "get_health_incident_conditions",
    "Child Document": _perm + "get_child_document_conditions",
    "Teacher Attendance": _perm + "get_teacher_attendance_conditions",
    "Teacher Salary Slip": _perm + "get_teacher_salary_slip_conditions",
}

has_permission = {
    "Child": _perm + "has_child_permission",
    "Child Attendance": _perm + "has_attendance_permission",
    "Child Meal Plan": _perm + "has_child_meal_plan_permission",
    "Child Transportation": _perm + "has_child_transportation_permission",
    "Child Service Assignment": _perm + "has_child_service_permission",
    "Medical Record": _perm + "has_medical_record_permission",
    "Health Incident": _perm + "has_health_incident_permission",
    "Child Document": _perm + "has_child_document_permission",
    "Teacher Attendance": _perm + "has_teacher_hr_permission",
    "Teacher Salary Slip": _perm + "has_teacher_hr_permission",
}

website_route_rules = []

# Parent API documentation (static page generated from baby_care/api/spec.py)
website_redirects = [
    {"source": "/parent-api", "target": "/assets/baby_care/parent-api/index.html"},
]
app_include_css = ["/assets/baby_care/css/baby_care_navbar.css"]
app_include_js = ["/assets/baby_care/js/baby_care_navbar.js"]

# QR code of a child in print formats: {{ child_qr_image(doc.name) }}
jinja = {"methods": ["baby_care.baby_care_management.utils.qr.child_qr_image"]}
