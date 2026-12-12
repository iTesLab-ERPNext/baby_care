"""
Integration tests for Baby Care Management.

Run on any Frappe site with the app installed (ERPNext is not needed):

    bench --site <site> set-config allow_tests true
    bench --site <site> run-tests --module baby_care.tests.test_baby_care

The suite installs the tracked demo data set once (Data Management →
Install Test Data), runs against those real records and removes them again.
"""
import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, flt, today

from baby_care.baby_care_management.api import seed


def _user(email, roles):
    if not frappe.db.exists("User", email):
        frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}).insert(ignore_permissions=True)
    user = frappe.get_doc("User", email)
    user.roles = []
    user.save(ignore_permissions=True)
    user.add_roles(*roles)
    return email


class BabyCareTestBase(FrappeTestCase):
    installed_here = False

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        if not seed._registry():
            seed.install_test_data()
            BabyCareTestBase.installed_here = True
        cls.kids = {c.first_name: c.name for c in frappe.get_all("Child", {"full_name": ("like", "%[TEST]%")}, ["name", "first_name"])}

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        if BabyCareTestBase.installed_here:
            seed.clear_test_data()
            BabyCareTestBase.installed_here = False
        super().tearDownClass()

    def tearDown(self):
        frappe.set_user("Administrator")


class TestWorkspace(BabyCareTestBase):
    def test_workspace_links_resolve(self):
        ws = frappe.get_doc("Workspace", "Baby Care Management")
        cards = [l.label for l in ws.links if l.type == "Card Break"]
        for title in ("Dashboard", "Parents & Children", "Subscriptions & Billing", "Health & Documents", "Services & Activities",
                      "Staff & Attendance", "Purchases", "Human Resources", "Reports", "Configuration", "Data Management"):
            self.assertIn(title, cards)
        for link in ws.links:
            if link.type == "Card Break":
                continue
            self.assertIn(link.link_type, ("DocType", "Report", "Page"), link.label)
            if link.link_type == "DocType":
                self.assertFalse(frappe.db.get_value("DocType", link.link_to, "istable"), link.link_to)
            else:
                self.assertTrue(frappe.db.exists(link.link_type, link.link_to), link.link_to)
        content = json.loads(ws.content)
        names = {b["data"].get("card_name") for b in content if b["type"] == "card"}
        self.assertEqual(names, set(cards))

    def test_desk_renders_cards(self):
        from frappe.desk.desktop import get_desktop_page

        page = get_desktop_page(json.dumps({"name": "Baby Care Management", "title": "Baby Care Management", "public": 1}))
        self.assertGreaterEqual(len(page["cards"]["items"]), 9)
        self.assertTrue(all(c["links"] for c in page["cards"]["items"]))

    def test_number_cards_compute(self):
        from baby_care.baby_care_management.setup.desk import NUMBER_CARDS

        for label, _method, _color in NUMBER_CARDS:
            card = frappe.get_doc("Number Card", label)
            self.assertIn("value", frappe.get_attr(card.method)())
        from baby_care.baby_care_management.api.dashboard import enrolled_children

        self.assertGreaterEqual(enrolled_children()["value"], 5)


class TestBilling(BabyCareTestBase):
    def _inv(self, child):
        sub = frappe.db.get_value("Child Subscription", {"child": self.kids[child], "docstatus": 1}, "name")
        return frappe.get_doc("Nursery Invoice", {"child_subscription": sub, "docstatus": 1})

    def _pay(self, parent, amount, allocations=None, submit=True):
        pay = frappe.get_doc({"doctype": "Nursery Payment", "parent_profile": parent, "amount": amount, "mode_of_payment": "Cash",
                              "allocations": allocations or []})
        pay.insert(ignore_permissions=True)
        if submit:
            pay.submit()
        return pay

    def test_invoice_amounts_and_family_discount(self):
        lina_sub = frappe.db.get_value("Child Subscription", {"child": self.kids["Lina"], "docstatus": 1}, ["name", "discount_percent", "final_amount"], as_dict=True)
        self.assertEqual(flt(lina_sub.discount_percent), 10, "second child of the same parent gets the family discount")
        inv = self._inv("Lina")
        # quarterly plan 990 + 3 months of transport at 40, minus 10%
        self.assertAlmostEqual(flt(inv.grand_total), (990 + 120) * 0.9, places=2)
        self.assertEqual(inv.child, self.kids["Lina"])
        self.assertEqual(inv.status, "Unpaid")
        self.assertEqual(flt(inv.outstanding_amount), flt(inv.grand_total))
        self.assertEqual(frappe.db.get_value("Child Subscription Invoice", {"invoice": inv.name}, "status"), "Unpaid")

    def test_duplicate_period_is_blocked(self):
        from baby_care.baby_care_management.utils.billing import create_subscription_invoice

        sub = frappe.get_doc("Child Subscription", {"child": self.kids["Adam"], "docstatus": 1})
        nxt = sub.next_billing_date
        frappe.db.set_value("Child Subscription", sub.name, "next_billing_date", sub.start_date)
        with self.assertRaises(frappe.ValidationError):
            create_subscription_invoice(sub.name)
        frappe.db.set_value("Child Subscription", sub.name, "next_billing_date", nxt)

    def test_demo_payment_settled_first_invoice(self):
        inv = self._inv("Adam")
        self.assertEqual(inv.status, "Paid")
        self.assertEqual(flt(inv.outstanding_amount), 0)

    def test_demo_data_covers_every_doctype_and_logins(self):
        from baby_care.baby_care_management.api.seed import DEMO_PASSWORD, demo_logins
        from frappe.utils.password import check_password

        for dt in frappe.get_all("DocType", {"module": "Baby Care Management", "istable": 0, "issingle": 0}, pluck="name"):
            if dt != "Parent App Device":  # filled by phones
                self.assertTrue(frappe.db.count(dt), f"no demo record for {dt}")
        statuses = set(frappe.get_all("Nursery Invoice", {"docstatus": 1}, pluck="status"))
        self.assertTrue({"Paid", "Partly Paid", "Unpaid", "Overdue"} <= statuses, statuses)
        logins = {l["login"]: l for l in demo_logins()}
        self.assertEqual(set(logins), {"sara@babycare.demo", "karim@babycare.demo", "amira@babycare.demo"})
        self.assertEqual(sorted(logins["sara@babycare.demo"]["children"]), ["Adam", "Lina"])
        self.assertEqual(check_password("amira@babycare.demo", DEMO_PASSWORD), "amira@babycare.demo")

    def test_partial_payment_then_full(self):
        inv = self._inv("Omar")  # the demo data already paid half of it
        start = flt(inv.outstanding_amount)
        start_status = inv.status
        self.assertGreater(start, 0)
        part = flt(start / 2, 2)
        p1 = self._pay(inv.parent_profile, part, [{"invoice": inv.name, "allocated_amount": part}])
        inv.reload()
        self.assertEqual(inv.status, "Partly Paid")
        self.assertAlmostEqual(flt(inv.outstanding_amount), start - part, places=2)
        self.assertEqual(frappe.db.get_value("Child Subscription Invoice", {"invoice": inv.name}, "status"), "Partly Paid")
        with self.assertRaises(frappe.ValidationError):  # more than what is left
            self._pay(inv.parent_profile, inv.grand_total, [{"invoice": inv.name, "allocated_amount": inv.grand_total}])
        p2 = self._pay(inv.parent_profile, flt(inv.outstanding_amount), [{"invoice": inv.name, "allocated_amount": inv.outstanding_amount}])
        inv.reload()
        self.assertEqual(inv.status, "Paid")
        with self.assertRaises(frappe.ValidationError):  # paid invoices cannot be cancelled
            inv.cancel()
        p2.cancel()
        p1.cancel()
        inv.reload()
        self.assertEqual(inv.status, start_status)
        self.assertAlmostEqual(flt(inv.outstanding_amount), start, places=2)

    def test_auto_allocation_oldest_first_and_credit(self):
        from baby_care.baby_care_management.utils.billing import open_invoices, parent_credit

        yasmine, rayan = self._inv("Yasmine"), self._inv("Rayan")
        parent = yasmine.parent_profile
        self.assertEqual(parent, rayan.parent_profile)
        frappe.db.set_value("Nursery Invoice", rayan.name, "due_date", add_days(yasmine.due_date, -1))
        expected = [i.name for i in open_invoices(parent)]  # oldest due date first (the overdue one leads)
        self.assertLess(expected.index(rayan.name), expected.index(yasmine.name))
        total = sum(flt(i.outstanding_amount) for i in open_invoices(parent))
        credit_before = parent_credit(parent)
        pay = self._pay(parent, total + 25, submit=False)
        self.assertEqual([r.invoice for r in pay.allocations], expected)
        self.assertAlmostEqual(flt(pay.unallocated_amount), 25, places=2)
        pay.submit()
        self.assertAlmostEqual(parent_credit(parent) - credit_before, 25, places=2)
        self.assertEqual(frappe.db.get_value("Nursery Invoice", yasmine.name, "status"), "Paid")
        pay.cancel()
        self.assertEqual(frappe.db.get_value("Nursery Invoice", rayan.name, "status"), "Unpaid")
        frappe.db.set_value("Nursery Invoice", rayan.name, "due_date", yasmine.due_date)

    def test_payment_rules(self):
        inv = self._inv("Lina")
        other = frappe.db.get_value("Parent Profile", {"first_name": "Karim", "last_name": ("like", "%[TEST]")}, "name")
        with self.assertRaises(frappe.ValidationError):  # another family's invoice
            self._pay(other, 10, [{"invoice": inv.name, "allocated_amount": 10}])
        with self.assertRaises(frappe.ValidationError):  # allocations above the amount received
            self._pay(inv.parent_profile, 10, [{"invoice": inv.name, "allocated_amount": 20}])
        with self.assertRaises(frappe.ValidationError):
            self._pay(inv.parent_profile, 0)

    def test_manual_invoice_with_tax_and_overdue(self):
        from baby_care.baby_care_management.utils.billing import refresh_overdue

        parent = frappe.db.get_value("Parent Profile", {"first_name": "Karim", "last_name": ("like", "%[TEST]")}, "name")
        inv = frappe.get_doc({"doctype": "Nursery Invoice", "parent_profile": parent, "child": self.kids["Omar"],
                              "posting_date": add_days(today(), -40), "due_date": add_days(today(), -10),
                              "discount_percent": 10, "tax_rate": 19,
                              "items": [{"description": "Photo album", "qty": 2, "rate": 50}]})
        inv.insert()
        self.assertAlmostEqual(flt(inv.total), 100, places=2)
        self.assertAlmostEqual(flt(inv.grand_total), 90 * 1.19, places=2)
        inv.submit()
        self.assertEqual(inv.status, "Overdue")
        frappe.db.set_value("Nursery Invoice", inv.name, "status", "Unpaid")
        refresh_overdue()
        self.assertEqual(frappe.db.get_value("Nursery Invoice", inv.name, "status"), "Overdue")
        inv.reload()
        inv.cancel()
        self.assertEqual(frappe.db.get_value("Nursery Invoice", inv.name, "status"), "Cancelled")
        with self.assertRaises(frappe.ValidationError):  # child of another family
            frappe.get_doc({"doctype": "Nursery Invoice", "parent_profile": parent, "child": self.kids["Adam"],
                            "items": [{"description": "x", "rate": 1}]}).insert()


class TestSubscriptionRules(BabyCareTestBase):
    def test_overlapping_subscription_rejected(self):
        child = frappe.get_doc("Child", self.kids["Adam"])
        dup = frappe.get_doc({"doctype": "Child Subscription", "child": child.name, "parent_profile": child.parents[0].parent_profile,
                              "subscription_plan": "Monthly Full Day", "start_date": today()})
        with self.assertRaises(frappe.ValidationError):
            dup.insert()

    def test_parent_must_be_linked(self):
        stranger = frappe.db.get_value("Parent Profile", {"first_name": "Karim", "last_name": ("like", "%[TEST]")}, "name")
        sub = frappe.get_doc({"doctype": "Child Subscription", "child": self.kids["Adam"], "parent_profile": stranger,
                              "subscription_plan": "Monthly Full Day", "start_date": add_months(today(), 24)})
        with self.assertRaises(frappe.ValidationError):
            sub.insert()

    def test_parent_missing_after_upgrade(self):
        """Sites upgraded from 1.x have submitted subscriptions without a parent."""
        from baby_care.baby_care_management.utils.billing import create_subscription_invoice

        sub = frappe.get_doc("Child Subscription", {"child": self.kids["Lina"], "docstatus": 1})
        parent = sub.parent_profile
        frappe.db.set_value("Child Subscription", sub.name, "parent_profile", None)
        with self.assertRaises(frappe.ValidationError):
            create_subscription_invoice(sub.name)
        sub.reload()
        sub.parent_profile = parent
        sub.save()  # allowed on a submitted subscription that has none
        self.assertEqual(frappe.db.get_value("Child Subscription", sub.name, "parent_profile"), parent)
        sub.reload()
        sub.parent_profile = frappe.db.get_value("Parent Profile", {"first_name": "Karim", "last_name": ("like", "%[TEST]")}, "name")
        with self.assertRaises(frappe.ValidationError):
            sub.save()

    def test_suspend_resume_renew(self):
        sub = frappe.get_doc("Child Subscription", {"child": self.kids["Rayan"], "docstatus": 1})
        end = sub.end_date
        sub.suspend("holiday")
        self.assertEqual(frappe.db.get_value("Child", sub.child, "subscription_status"), "Suspended")
        sub.reload(); sub.resume()
        sub.reload(); new_end = sub.renew()
        self.assertGreater(str(new_end), str(end))
        self.assertEqual(frappe.db.get_value("Child Subscription", sub.name, "status"), "Active")


class TestBusinessRules(BabyCareTestBase):
    def test_child_requires_parent(self):
        child = frappe.get_doc({"doctype": "Child", "first_name": "No", "last_name": "Parent", "date_of_birth": "2023-01-01", "gender": "Male"})
        with self.assertRaises(frappe.ValidationError):
            child.insert()

    def test_inactive_teacher_cannot_be_assigned(self):
        t = frappe.get_doc({"doctype": "Teacher Profile", "full_name": "Inactive Teacher [UT]", "employment_status": "Inactive"}).insert()
        child = frappe.get_doc("Child", self.kids["Adam"])
        child.assigned_teacher = t.name
        with self.assertRaises(frappe.ValidationError):
            child.save()
        frappe.delete_doc("Teacher Profile", t.name, force=True)

    def test_class_capacity(self):
        cls = frappe.get_doc("Nursery Class", {"class_name": "Butterflies [TEST]"})
        cls.capacity = 1
        with self.assertRaises(frappe.ValidationError):
            cls.save()

    def test_meal_plan_respects_allergy(self):
        plan = frappe.get_doc({"doctype": "Child Meal Plan", "child": self.kids["Omar"], "meal_plan": "Standard Week", "start_date": today(), "is_active": 1})
        with self.assertRaises(frappe.ValidationError):
            plan.insert()

    def test_pickup_must_be_authorized(self):
        att = frappe.get_doc({"doctype": "Child Attendance", "child": self.kids["Adam"], "attendance_date": add_days(today(), -60),
                              "status": "Present", "check_in_time": "08:00:00", "check_out_time": "16:00:00", "pickup_person": "Unknown Person"})
        with self.assertRaises(frappe.ValidationError):
            att.insert()
        att.pickup_person = "Grandma [TEST]"
        att.insert()
        att.delete()

    def test_one_attendance_per_day(self):
        existing = frappe.get_all("Child Attendance", {"child": self.kids["Adam"]}, ["attendance_date"], limit=1)[0]
        dup = frappe.get_doc({"doctype": "Child Attendance", "child": self.kids["Adam"], "attendance_date": existing.attendance_date, "status": "Present"})
        with self.assertRaises(frappe.ValidationError):
            dup.insert()

    def test_absent_clears_times(self):
        att = frappe.get_doc({"doctype": "Child Attendance", "child": self.kids["Lina"], "attendance_date": add_days(today(), -61), "status": "Absent", "absence_reason": "Sick"}).insert()
        self.assertFalse(att.check_in_time)
        self.assertFalse(att.check_out_time)
        att.delete()


class TestScheduler(BabyCareTestBase):
    def test_daily_tasks_and_deduplication(self):
        from baby_care.baby_care_management.utils import scheduler

        scheduler.daily_tasks()
        first = frappe.db.count("Notification Log", {"subject": ("like", "Missing documents%")})
        scheduler.daily_tasks()
        self.assertEqual(first, frappe.db.count("Notification Log", {"subject": ("like", "Missing documents%")}))

    def test_expired_subscription_is_closed(self):
        sub = frappe.get_doc("Child Subscription", {"child": self.kids["Yasmine"], "docstatus": 1})
        end = sub.end_date
        frappe.db.set_value("Child Subscription", sub.name, "end_date", add_days(today(), -1))
        from baby_care.baby_care_management.utils.scheduler import update_subscription_lifecycle

        update_subscription_lifecycle()
        self.assertEqual(frappe.db.get_value("Child Subscription", sub.name, "status"), "Expired")
        frappe.db.set_value("Child Subscription", sub.name, {"end_date": end, "status": "Active"})


class TestPermissions(BabyCareTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.teacher = _user("ut-teacher@bc.test", ["Nursery Teacher"])
        cls.accountant = _user("ut-acc@bc.test", ["Nursery Accountant"])
        cls.medical = _user("ut-med@bc.test", ["Nursery Medical Staff"])
        cls.admin = _user("ut-admin@bc.test", ["Nursery Administrator"])
        leila = frappe.db.get_value("Teacher Profile", {"full_name": ("like", "Leila%[TEST]")}, "name")
        frappe.db.set_value("Teacher Profile", leila, "user_account", cls.teacher)

    def test_admin_sees_everything(self):
        frappe.set_user(self.admin)
        self.assertTrue(set(self.kids.values()) <= set(frappe.get_list("Child", pluck="name", limit_page_length=0)))
        self.assertEqual(len(frappe.get_list("Medical Record", filters={"child": ("in", list(self.kids.values()))}, pluck="name")), 5)

    def test_teacher_restricted_to_assigned_children(self):
        frappe.set_user(self.teacher)
        visible = set(frappe.get_list("Child", filters={"name": ("in", list(self.kids.values()))}, pluck="name"))
        self.assertEqual(visible, {self.kids["Adam"], self.kids["Omar"]})
        self.assertFalse(frappe.has_permission("Child", "read", doc=self.kids["Lina"]))
        self.assertFalse(frappe.has_permission("Medical Record", "read"))
        self.assertFalse(frappe.has_permission("Nursery Invoice", "read"))

    def test_accountant_no_medical(self):
        frappe.set_user(self.accountant)
        self.assertTrue(frappe.has_permission("Child Subscription", "read"))
        self.assertTrue(frappe.has_permission("Nursery Invoice", "create"))
        self.assertTrue(frappe.has_permission("Nursery Payment", "submit"))
        self.assertFalse(frappe.has_permission("Medical Record", "read"))

    def test_medical_no_finance(self):
        frappe.set_user(self.medical)
        self.assertTrue(frappe.has_permission("Medical Record", "read"))
        self.assertFalse(frappe.has_permission("Nursery Invoice", "read"))
        self.assertFalse(frappe.has_permission("Child Subscription", "read"))


class TestSchemaAndDesk(FrappeTestCase):
    """Regression guards for issues that only showed up in the browser."""

    def test_table_fields_are_valid(self):
        for dt in frappe.get_all("DocType", {"module": "Baby Care Management", "istable": 0}, pluck="name"):
            for df in frappe.get_meta(dt).fields:
                if df.fieldtype not in ("Table", "Table MultiSelect"):
                    continue
                child = frappe.get_meta(df.options)
                self.assertTrue(child.istable, f"{dt}.{df.fieldname} must point to a child table")
                if df.fieldtype == "Table MultiSelect":
                    links = [f for f in child.fields if f.fieldtype == "Link"]
                    self.assertEqual(len(links), 1, f"{dt}.{df.fieldname}: Table MultiSelect needs exactly one Link column")
                    self.assertEqual(len(child.fields), 1, f"{dt}.{df.fieldname}: use Table for multi-column rows (grid needed by set_query)")

    def test_count_widgets_have_no_currency(self):
        from baby_care.baby_care_management.setup.desk import MONEY_CARDS, MONEY_CHARTS, NUMBER_CARDS, _charts

        for label, _m, _c in NUMBER_CARDS:
            cur = frappe.db.get_value("Number Card", label, "currency")
            self.assertEqual(bool(cur), label in MONEY_CARDS, label)
        for chart in _charts():
            cur = frappe.db.get_value("Dashboard Chart", chart["chart_name"], "currency")
            self.assertEqual(bool(cur), chart["chart_name"] in MONEY_CHARTS, chart["chart_name"])


class TestNavbarMenu(BabyCareTestBase):
    def _routes(self, user):
        from baby_care.baby_care_management.api.navigation import get_menu

        menu = get_menu(user)
        return menu, [i["route"] for s in (menu or {}).get("sections", []) for i in s["items"]]

    def test_admin_menu_matches_workspace(self):
        from baby_care.baby_care_management.setup.desk import SECTIONS

        menu, routes = self._routes("Administrator")
        self.assertEqual([s["label"] for s in menu["sections"]], [t for t, _ in SECTIONS])
        self.assertIn("/app/child", routes)
        self.assertIn("/app/query-report/Revenue Report", routes)
        self.assertIn("/app/dashboard-view/Baby Care Dashboard", routes)

    def test_menu_follows_permissions(self):
        teacher = _user("ut-nav-teacher@bc.test", ["Nursery Teacher"])
        _menu, routes = self._routes(teacher)
        self.assertIn("/app/child-attendance", routes)
        for hidden in ("/app/nursery-invoice", "/app/medical-record", "/app/nursery-payment", "/app/permission-manager"):
            self.assertNotIn(hidden, routes)
        outsider = _user("ut-nav-none@bc.test", ["Blogger"])
        self.assertIsNone(self._routes(outsider)[0])


class TestParentAPI(BabyCareTestBase):
    """Parent API called as a real parent user (portal user of one family)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from baby_care.baby_care_management.api.parents import create_parent_user

        frappe.set_user("Administrator")
        cls.sara = frappe.db.get_value("Parent Profile", {"first_name": "Sara", "last_name": ("like", "%[TEST]")}, "name")
        # the demo data gives Sara an app login; create_parent_user reuses it (same e-mail)
        login = frappe.db.get_value("Parent Profile", cls.sara, "user") or "ut-parent@bc.test"
        cls.parent = create_parent_user(cls.sara, login, send_welcome_email=0)["user"]
        cls.outsider = _user("ut-outsider@bc.test", ["Nursery Teacher"])

    def setUp(self):
        frappe.set_user(self.parent)

    def test_parent_role_and_link(self):
        frappe.set_user("Administrator")
        self.assertIn("Nursery Parent", frappe.get_roles(self.parent))
        self.assertEqual(frappe.db.get_value("User", self.parent, "user_type"), "Website User")
        self.assertEqual(frappe.db.get_value("Parent Profile", self.sara, "user"), self.parent)

    def test_children_scoped_to_family(self):
        from baby_care.api import v1

        names = {c.full_name.split()[0] for c in v1.children()}
        self.assertEqual(names, {"Adam", "Lina"})

    def test_other_family_is_not_found(self):
        from baby_care.api import v1

        for endpoint in (v1.child, v1.child_tracking, v1.child_attendance, v1.child_meals, v1.child_incidents, v1.child_documents):
            with self.assertRaises(frappe.DoesNotExistError):
                endpoint(child=self.kids["Omar"])
        other_invoice = frappe.get_all("Nursery Invoice", {"parent_profile": ("!=", self.sara), "docstatus": 1}, pluck="name", limit=1)
        if other_invoice:
            with self.assertRaises(frappe.DoesNotExistError):
                v1.invoice(other_invoice[0])

    def test_tracking_and_billing(self):
        from baby_care.api import v1

        t = v1.child_tracking(child=self.kids["Adam"])
        self.assertIn("attendance_30_days", t)
        self.assertTrue(t["meals"] is not None)
        inv = v1.invoices()
        self.assertEqual(len(inv), 2)
        bal = v1.balance()
        self.assertAlmostEqual(bal["invoiced"], sum(i.grand_total for i in inv), places=2)
        self.assertGreater(bal["paid"], 0)  # the demo payment on Adam's invoice
        detail = v1.invoice(inv[0].name)
        self.assertTrue(detail["items"])
        pays = v1.payments()
        self.assertEqual(len(pays), 1)
        self.assertTrue(pays[0].invoices)
        self.assertTrue(any(f["type"] == "payment" for f in v1.notifications()))
        self.assertEqual(len(v1.subscriptions()), 2)

    def test_validation(self):
        from baby_care.api import v1

        with self.assertRaises(frappe.ValidationError):
            v1.invoices(status="bogus")
        with self.assertRaises(frappe.ValidationError):
            v1.child_attendance(child=self.kids["Adam"], from_date="not-a-date")

    def test_unlinked_user_refused(self):
        from baby_care.api import v1

        frappe.set_user(self.outsider)
        with self.assertRaises(frappe.PermissionError):
            v1.children()

    def test_openapi_matches_endpoints(self):
        from baby_care.api import spec, v1

        doc = spec.openapi()
        self.assertEqual(len(doc["paths"]), len(spec.ENDPOINTS))
        for name, *_ in spec.ENDPOINTS:
            self.assertTrue(callable(getattr(v1, name, None)), f"documented endpoint {name} is not implemented")


class TestClearAfterPayment(FrappeTestCase):
    """Clearing demo data must work after a user recorded a payment on a demo invoice."""

    def test_clear_with_paid_demo_invoice(self):
        frappe.set_user("Administrator")
        if not seed._registry():
            seed.install_test_data()
        inv = next((n for dt, n in seed._registry() if dt == "Nursery Invoice" and frappe.db.get_value("Nursery Invoice", n, "outstanding_amount")), None)
        if not inv:
            self.skipTest("no unpaid demo invoice")
        doc = frappe.get_doc("Nursery Invoice", inv)
        pay = frappe.get_doc({"doctype": "Nursery Payment", "parent_profile": doc.parent_profile, "amount": doc.outstanding_amount,
                              "allocations": [{"invoice": inv, "allocated_amount": doc.outstanding_amount}]}).insert(ignore_permissions=True)
        pay.submit()
        # a payslip made by hand for a demo teacher must not block clearing
        from baby_care.baby_care_management.utils import hr

        teacher = next(n for dt, n in seed._registry() if dt == "Teacher Profile")
        extra = hr.generate_slips(add_months(today(), -8))["created"]
        for n in extra:
            frappe.get_doc("Teacher Salary Slip", n).submit()
        seed.clear_test_data()
        self.assertFalse(frappe.db.exists("Nursery Invoice", inv))
        self.assertFalse(frappe.get_all("Teacher Salary Slip", {"teacher": teacher}))
        self.assertFalse(frappe.db.exists("Teacher Profile", teacher))
        self.assertFalse(frappe.db.exists("Nursery Payment", pay.name))
        self.assertEqual(frappe.db.count("Parent Profile", {"last_name": ("like", "%[TEST]")}), 0)
        self.assertEqual(frappe.db.count("Nursery Payment", {"parent_profile": doc.parent_profile}), 0)


class TestParentApp(BabyCareTestBase):
    """Parent App credentials (Parent Profile form) and the mobile endpoints."""

    login = "ut-app-parent@bc.test"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        cls.profile = frappe.get_doc({"doctype": "Parent Profile", "first_name": "UT", "last_name": "App Parent",
                                      "email": cls.login}).insert(ignore_permissions=True).name

    @classmethod
    def tearDownClass(cls):
        frappe.set_user("Administrator")
        for u in ("ut-app-parent@bc.test", "ut-app-parent2@bc.test"):
            if frappe.db.exists("User", u):
                frappe.delete_doc("User", u, force=True, ignore_permissions=True)
        frappe.delete_doc("Parent Profile", cls.profile, force=True, ignore_permissions=True)
        frappe.db.commit()
        super().tearDownClass()

    def _enable(self, password="Cedar#Lake58", login=None):
        frappe.set_user("Administrator")
        p = frappe.get_doc("Parent Profile", self.profile)
        p.app_access = 1
        p.app_login = login or self.login
        p.app_password = password
        p.save()
        return frappe.get_doc("Parent Profile", self.profile)

    def test_password_set_from_profile_form(self):
        from frappe.utils.password import check_password

        p = self._enable()
        self.assertEqual(p.user, self.login)
        self.assertEqual(check_password(self.login, "Cedar#Lake58"), self.login)
        self.assertIn("Nursery Parent", frappe.get_roles(self.login))
        self.assertEqual(frappe.db.get_value("User", self.login, "user_type"), "Website User")
        self.assertFalse(p.get("app_password"))
        self.assertFalse(frappe.db.exists("__Auth", {"doctype": "Parent Profile", "name": self.profile, "fieldname": "app_password"}))

    def test_weak_password_refused(self):
        frappe.set_user("Administrator")
        p = frappe.get_doc("Parent Profile", self.profile)
        p.app_access, p.app_login, p.app_password = 1, self.login, "short"
        with self.assertRaises(frappe.ValidationError):
            p.save()

    def test_staff_account_refused(self):
        frappe.set_user("Administrator")
        staff = _user("ut-app-staff@bc.test", ["Nursery Teacher"])
        frappe.db.set_value("User", staff, "user_type", "System User")
        p = frappe.get_doc("Parent Profile", self.profile)
        p.app_access, p.app_login = 1, staff
        with self.assertRaises(frappe.ValidationError):
            p.save()

    def test_login_used_by_another_parent_refused(self):
        self._enable()
        other = frappe.get_doc({"doctype": "Parent Profile", "first_name": "UT Other", "app_access": 1, "app_login": self.login})
        with self.assertRaises(frappe.ValidationError):
            other.insert()

    def test_change_password_rotates_token(self):
        from baby_care.api import v1

        self._enable()
        old = v1._api_token(self.login)
        self.assertEqual(old, v1._api_token(self.login))  # stable between logins
        frappe.set_user(self.login)
        with self.assertRaises(frappe.ValidationError):
            v1.change_password("wrong-one", "Maple#Road31")
        new = v1.change_password("Cedar#Lake58", "Maple#Road31")["token"]
        self.assertNotEqual(old.split(":")[1], new.split(":")[1])
        self.assertEqual(old.split(":")[0], new.split(":")[0])

    def test_register_device_and_feed(self):
        from baby_care.api import v1

        self._enable()
        frappe.set_user(self.login)
        with self.assertRaises(frappe.ValidationError):
            v1.register_device("not-a-token")
        v1.register_device("ExponentPushToken[ut-123]", "android", "Pixel")
        self.assertTrue(frappe.db.exists("Parent App Device", {"user": self.login, "push_token": "ExponentPushToken[ut-123]"}))
        self.assertFalse([f for f in v1.notifications() if f.get("child")])  # this parent has no children
        self.assertEqual(v1.balance()["invoiced"], 0)
        v1.app_logout(push_token="ExponentPushToken[ut-123]")
        self.assertFalse(frappe.db.exists("Parent App Device", {"user": self.login}))

    def test_login_change_renames_user(self):
        self._enable()
        p = self._enable(password=None, login="ut-app-parent2@bc.test")
        self.assertEqual(p.user, "ut-app-parent2@bc.test")
        self.assertFalse(frappe.db.exists("User", self.login))
        self._enable(password=None, login=self.login)
        self.assertEqual(frappe.db.get_value("Parent Profile", self.profile, "user"), self.login)

    def test_disable_signs_out(self):
        from baby_care.api import v1

        self._enable()
        frappe.set_user(self.login)
        v1.register_device("ExponentPushToken[ut-456]", "ios", "iPhone")
        frappe.set_user("Administrator")
        token = v1._api_token(self.login)
        p = frappe.get_doc("Parent Profile", self.profile)
        p.app_access = 0
        p.save()
        self.assertFalse(frappe.db.get_value("User", self.login, "enabled"))
        self.assertNotEqual(token, v1._api_token(self.login))
        self.assertFalse(frappe.db.exists("Parent App Device", {"user": self.login}))
        frappe.set_user(self.login)
        with self.assertRaises(frappe.PermissionError):
            v1.children()
        self._enable()
        self.assertTrue(frappe.db.get_value("User", self.login, "enabled"))

    def test_automatic_login_from_child(self):
        frappe.set_user("Administrator")
        frappe.db.set_single_value("Nursery Settings", "auto_create_parent_login", 1)
        prof = frappe.get_doc({"doctype": "Parent Profile", "first_name": "UT Auto", "last_name": "Parent",
                               "email": "ut-auto-parent@bc.test"}).insert()
        child = frappe.get_doc({"doctype": "Child", "first_name": "UT", "last_name": "Auto Kid", "date_of_birth": add_months(today(), -20),
                                "gender": "Female", "registration_date": today(), "parents": [{"parent_profile": prof.name, "relationship": "Mother"}]}).insert()
        self.assertEqual(frappe.db.get_value("Parent Profile", prof.name, "user"), "ut-auto-parent@bc.test")
        frappe.delete_doc("Child", child.name, force=True)
        frappe.delete_doc("Parent Profile", prof.name, force=True)
        self.assertFalse(frappe.db.get_value("User", "ut-auto-parent@bc.test", "enabled"))
        frappe.delete_doc("User", "ut-auto-parent@bc.test", force=True)


class TestNoERPNext(FrappeTestCase):
    """2.0 runs on the Frappe Framework alone."""

    def test_no_erpnext_doctypes_linked(self):
        erpnext_dts = {"Customer", "Sales Invoice", "Payment Entry", "Item", "Company", "Account", "Cost Center",
                       "Customer Group", "Territory", "Item Group", "Payment Terms Template", "Sales Taxes and Charges Template",
                       "Portal User", "Contact", "Address", "Employee"}
        for dt in frappe.get_all("DocType", {"module": "Baby Care Management"}, pluck="name"):
            for df in frappe.get_meta(dt).fields:
                if df.fieldtype in ("Link", "Table", "Table MultiSelect"):
                    self.assertNotIn(df.options, erpnext_dts, f"{dt}.{df.fieldname} links to {df.options}")
        from baby_care import hooks

        self.assertEqual(hooks.required_apps, ["frappe"])
        for dt in hooks.doc_events:
            self.assertEqual(frappe.db.get_value("DocType", dt, "module"), "Baby Care Management", dt)


class TestTeacherHR(BabyCareTestBase):
    """Teacher attendance and salary slips."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        cls.leila = frappe.db.get_value("Teacher Profile", {"full_name": ("like", "Leila%[TEST]")}, "name")
        cls.youssef = frappe.db.get_value("Teacher Profile", {"full_name": ("like", "Youssef%[TEST]")}, "name")
        cls.teacher_user = _user("ut-leila@bc.test", ["Nursery Teacher"])
        frappe.db.set_value("Teacher Profile", cls.leila, "user_account", cls.teacher_user)

    def setUp(self):
        frappe.set_user("Administrator")

    def _att(self, teacher, day, status="Present", cin=None, cout=None, leave=None):
        name = frappe.db.get_value("Teacher Attendance", {"teacher": teacher, "attendance_date": day}, "name")
        if name:
            frappe.delete_doc("Teacher Attendance", name, force=True)
        return frappe.get_doc({"doctype": "Teacher Attendance", "teacher": teacher, "attendance_date": day, "status": status,
                               "check_in": cin, "check_out": cout, "leave_type": leave}).insert()

    def test_late_and_hours_computed(self):
        day = add_days(today(), -60)
        a = self._att(self.leila, day, cin="08:05:00", cout="16:35:00")  # start 08:00, grace 10
        self.assertEqual(a.status, "Present")
        self.assertEqual(a.late_minutes, 5)
        self.assertAlmostEqual(a.working_hours, 8.5)
        a.check_in = "08:40:00"
        a.save()
        self.assertEqual(a.status, "Late")
        self.assertEqual(a.late_minutes, 40)
        absent = self._att(self.youssef, day, status="Absent", cin="09:00:00")
        self.assertFalse(absent.check_in)
        with self.assertRaises(frappe.ValidationError):  # one per teacher and day
            frappe.get_doc({"doctype": "Teacher Attendance", "teacher": self.leila, "attendance_date": day, "status": "Present"}).insert()
        with self.assertRaises(frappe.ValidationError):  # future
            frappe.get_doc({"doctype": "Teacher Attendance", "teacher": self.leila, "attendance_date": add_days(today(), 2)}).insert()
        with self.assertRaises(frappe.ValidationError):  # check-out before check-in
            frappe.get_doc({"doctype": "Teacher Attendance", "teacher": self.leila, "attendance_date": add_days(today(), -61),
                            "check_in": "10:00:00", "check_out": "09:00:00"}).insert()

    def test_bulk_day_sheet(self):
        from baby_care.baby_care_management.utils import hr

        day = add_days(today(), -62)
        rows = hr.day_sheet(day)
        teachers = {r["teacher"] for r in rows}
        self.assertTrue({self.leila, self.youssef} <= teachers)
        rows = [dict(r, status="Present") for r in rows if r["teacher"] in (self.leila, self.youssef)]
        rows[0]["status"] = "On Leave"
        self.assertEqual(hr.mark_attendance(day, rows)["saved"], 2)
        self.assertEqual(hr.mark_attendance(day, rows)["saved"], 2)  # saving again updates, no duplicate
        self.assertEqual(frappe.db.count("Teacher Attendance", {"attendance_date": day, "teacher": ("in", [self.leila, self.youssef])}), 2)
        self.assertEqual(frappe.db.get_value("Teacher Attendance", {"attendance_date": day, "teacher": rows[0]["teacher"]}, "leave_type"), "Paid Leave")

    def test_salary_slip_calculation(self):
        from baby_care.baby_care_management.utils import hr

        month = add_months(today(), -3)
        start, end, label = hr.period_of(month)
        for d, st, leave in ((start, "Absent", None), (add_days(start, 1), "Half Day", None), (add_days(start, 2), "On Leave", "Unpaid Leave"),
                             (add_days(start, 3), "On Leave", "Sick Leave"), (add_days(start, 4), "Present", None)):
            self._att(self.youssef, d, st, cin="08:30:00" if st in ("Present", "Half Day") else None, leave=leave)
        slip = frappe.get_doc({"doctype": "Teacher Salary Slip", "teacher": self.youssef, "start_date": start, "end_date": end,
                               "working_days": 20, "base_salary": 1000, "social_security_rate": 10,
                               "earnings": [{"component": "Transport", "amount": 100}],
                               "deductions": [{"component": "Advance", "amount": 50}]}).insert()
        self.assertEqual(slip.payroll_month, label)
        self.assertEqual(slip.unpaid_days, 2.5)          # absent 1 + half 0.5 + unpaid leave 1
        self.assertEqual(slip.paid_leave_days, 1)
        self.assertEqual(slip.days_present, 1.5)
        self.assertAlmostEqual(slip.gross_pay, 1100)
        self.assertAlmostEqual(slip.absence_deduction, 125)      # 1000 / 20 × 2.5
        self.assertAlmostEqual(slip.social_security, 97.5)       # (1100 − 125) × 10 %
        self.assertAlmostEqual(slip.net_pay, 1100 - 125 - 97.5 - 50)
        with self.assertRaises(frappe.ValidationError):  # one slip per teacher and month
            frappe.get_doc({"doctype": "Teacher Salary Slip", "teacher": self.youssef, "start_date": start, "end_date": end,
                            "working_days": 20, "base_salary": 1000}).insert()
        slip.submit()
        self.assertEqual(slip.status, "Submitted")
        with self.assertRaises(frappe.ValidationError):  # attendance locked by the submitted slip
            self._att(self.youssef, add_days(start, 5))
        slip.mark_paid(payment_reference="T-1")
        self.assertEqual(frappe.db.get_value("Teacher Salary Slip", slip.name, "status"), "Paid")
        with self.assertRaises(frappe.ValidationError):
            slip.reload(); slip.mark_paid()
        slip.reload(); slip.cancel()
        self.assertEqual(frappe.db.get_value("Teacher Salary Slip", slip.name, "status"), "Cancelled")
        self._att(self.youssef, add_days(start, 5))  # unlocked again

    def test_generate_slips_for_month(self):
        from baby_care.baby_care_management.utils import hr

        month = add_months(today(), -5)
        r = hr.generate_slips(month)
        made = [frappe.get_doc("Teacher Salary Slip", n) for n in r["created"]]
        self.assertTrue({self.leila, self.youssef} <= {s.teacher for s in made})
        leila = next(s for s in made if s.teacher == self.leila)
        self.assertEqual(leila.base_salary, frappe.db.get_value("Teacher Profile", self.leila, "base_salary"))
        self.assertEqual(leila.docstatus, 0)
        again = hr.generate_slips(month)
        self.assertFalse(set(again["created"]) & {s.name for s in made})  # not twice

    def test_demo_payslips(self):
        slips = frappe.get_all("Teacher Salary Slip", {"teacher": ("in", [self.leila, self.youssef]), "docstatus": 1},
                               ["status", "net_pay", "gross_pay"])
        self.assertIn("Paid", {s.status for s in slips})
        self.assertTrue(all(0 < s.net_pay < s.gross_pay for s in slips))

    def test_teacher_sees_only_own_records(self):
        frappe.set_user(self.teacher_user)
        atts = frappe.get_list("Teacher Attendance", pluck="teacher", limit_page_length=0)
        self.assertTrue(atts)
        self.assertEqual(set(atts), {self.leila})
        slips = frappe.get_list("Teacher Salary Slip", pluck="teacher", limit_page_length=0)
        self.assertEqual(set(slips), {self.leila})
        other = frappe.get_all("Teacher Salary Slip", {"teacher": self.youssef}, pluck="name", limit=1)
        if other:
            self.assertFalse(frappe.has_permission("Teacher Salary Slip", "read", other[0]))
        self.assertFalse(frappe.has_permission("Teacher Salary Slip", "create"))
        self.assertFalse(frappe.has_permission("Teacher Attendance", "create"))
        # the salary on the teacher profiles is not readable by teachers
        doc = frappe.get_doc("Teacher Profile", self.youssef)
        self.assertNotIn("base_salary", [df.fieldname for df in doc.meta.fields if doc.has_permlevel_access_to(df.fieldname)])
        frappe.set_user(_user("ut-hr-recep@bc.test", ["Nursery Receptionist"]))
        self.assertTrue(frappe.has_permission("Teacher Attendance", "create"))
        self.assertFalse(frappe.has_permission("Teacher Salary Slip", "read"))
        frappe.set_user(_user("ut-hr-acc@bc.test", ["Nursery Accountant"]))
        self.assertTrue(frappe.has_permission("Teacher Salary Slip", "submit"))
        self.assertTrue(frappe.get_doc("Teacher Profile", self.youssef).has_permlevel_access_to("base_salary"))

    def test_hr_reports(self):
        from baby_care.baby_care_management.report.payroll_register.payroll_register import execute as payroll
        from baby_care.baby_care_management.report.teacher_attendance_summary.teacher_attendance_summary import execute as summary
        from frappe.utils import get_first_day, get_last_day

        start = get_first_day(add_months(today(), -1))
        cols, rows, _m, _c, _s = summary({"from_date": start, "to_date": get_last_day(start)})
        leila = next(r for r in rows if r["teacher"] == self.leila)
        self.assertGreater(leila["days_worked"], 10)
        cols, rows, _m, _c, s = payroll({"payroll_month": start.strftime("%Y-%m")})
        self.assertGreaterEqual(len(rows), 2)
        total = next(x for x in s if x["label"] == "Total Net Pay")["value"]
        self.assertAlmostEqual(total, sum(r.net_pay for r in rows), places=2)


class TestPurchases(BabyCareTestBase):
    """Suppliers, purchases of products and miscellaneous expenses, supplier payments."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        frappe.set_user("Administrator")
        cls.food = frappe.db.get_value("Nursery Supplier", {"supplier_name": ("like", "Épicerie%[TEST]")}, "name")
        cls.plumber = frappe.db.get_value("Nursery Supplier", {"supplier_name": ("like", "Plomberie%[TEST]")}, "name")
        cls.milk = frappe.db.get_value("Nursery Product", {"product_name": ("like", "Lait%[TEST]")}, "name")
        cls.accountant = _user("ut-pur-acc@bc.test", ["Nursery Accountant"])
        cls.receptionist = _user("ut-pur-rec@bc.test", ["Nursery Receptionist"])
        cls.teacher = _user("ut-pur-tea@bc.test", ["Nursery Teacher"])

    def _purchase(self, supplier=None, lines=None, submit=True, **kw):
        doc = frappe.get_doc(dict({"doctype": "Nursery Purchase", "supplier": supplier or self.food, "purchase_date": today(),
                                   "items": lines or [{"product": self.milk, "qty": 10, "rate": 1.5}]}, **kw))
        doc.insert()
        if submit:
            doc.submit()
        return doc

    def test_totals_discount_vat_and_due_date(self):
        doc = self._purchase(lines=[{"product": self.milk, "qty": 10, "rate": 2},
                                    {"description": "Gaz (bouteille)", "qty": 2, "rate": 25}],
                             discount_amount=10, tax_rate=19, submit=False)
        self.assertEqual(doc.total, 70)
        self.assertAlmostEqual(doc.tax_amount, 11.4)            # 19 % of 60
        self.assertAlmostEqual(doc.grand_total, 71.4)
        self.assertEqual(doc.items[0].category, "Food & Groceries")   # from the product
        self.assertEqual(doc.items[1].category, "Food & Groceries")   # from the supplier / header
        self.assertEqual(frappe.utils.getdate(doc.due_date), frappe.utils.getdate(add_days(today(), 15)))   # supplier terms: 15 days
        self.assertEqual(doc.status, "Draft")
        with self.assertRaises(frappe.ValidationError):  # discount above total
            doc.discount_amount = 100
            doc.save()

    def test_payments_and_statuses(self):
        doc = self._purchase(lines=[{"description": "Peinture salle 2", "qty": 1, "rate": 300}], supplier=self.plumber)
        self.assertEqual(doc.status, "Unpaid")
        self.assertEqual(doc.items[0].category, "Maintenance & Repairs")
        with self.assertRaises(frappe.ValidationError):
            doc.record_payment(400)
        doc.record_payment(100, today(), "Cash")
        doc.reload()
        self.assertEqual((doc.status, doc.paid_amount, doc.outstanding_amount), ("Partly Paid", 100, 200))
        doc.record_payment(200, today(), "Cheque", "CHQ-1")
        doc.reload()
        self.assertEqual((doc.status, doc.outstanding_amount, len(doc.payments)), ("Paid", 0, 2))
        doc.cancel()
        self.assertEqual(frappe.db.get_value("Nursery Purchase", doc.name, "status"), "Cancelled")

    def test_cash_purchase_updates_product_and_overdue_job(self):
        doc = self._purchase(lines=[{"product": self.milk, "qty": 5, "rate": 1.6}], paid_on_purchase=1, payment_mode="Cash")
        self.assertEqual(doc.status, "Paid")
        self.assertEqual(flt(frappe.db.get_value("Nursery Product", self.milk, "last_price")), 1.6)
        late = self._purchase(purchase_date=add_days(today(), -40), due_date=add_days(today(), -10))
        self.assertEqual(late.status, "Overdue")
        frappe.db.set_value("Nursery Purchase", late.name, "status", "Unpaid")
        from baby_care.baby_care_management.utils.scheduler import refresh_overdue_purchases

        refresh_overdue_purchases()
        self.assertEqual(frappe.db.get_value("Nursery Purchase", late.name, "status"), "Overdue")

    def test_rules(self):
        with self.assertRaises(frappe.ValidationError):  # future date
            self._purchase(purchase_date=add_days(today(), 3), submit=False)
        self._purchase(supplier_invoice_no="UT-DUP-1", submit=False)
        with self.assertRaises(frappe.ValidationError):  # same supplier invoice twice
            self._purchase(supplier_invoice_no="UT-DUP-1", submit=False)
        with self.assertRaises(frappe.ValidationError):  # duplicate supplier name
            frappe.get_doc({"doctype": "Nursery Supplier", "supplier_name": frappe.db.get_value("Nursery Supplier", self.food, "supplier_name")}).insert()

    def test_demo_purchases_and_reports(self):
        statuses = set(frappe.get_all("Nursery Purchase", {"supplier": ("like", "%")}, pluck="status"))
        self.assertTrue({"Paid", "Partly Paid", "Unpaid", "Overdue", "Draft"} <= statuses, statuses)
        from baby_care.baby_care_management.report.nursery_purchase_analysis import nursery_purchase_analysis as ana
        from baby_care.baby_care_management.report.nursery_purchase_register import nursery_purchase_register as reg

        period = {"from_date": add_days(today(), -120), "to_date": today()}
        _c, rows, _m, _ch, summary = reg.execute(period)
        total = sum(flt(r.grand_total) for r in rows)
        self.assertAlmostEqual(summary[1]["value"], total, places=2)
        for group in ("Supplier", "Category", "Month", "Product"):
            _c, grouped, _m, chart, _s = ana.execute(dict(period, group_by=group))
            self.assertAlmostEqual(sum(r.amount for r in grouped), total, places=1, msg=group)
            self.assertTrue(chart)
        _c, cats, *_ = ana.execute(dict(period, group_by="Category"))
        self.assertGreaterEqual(len(cats), 4)
        _c, one, *_ = reg.execute(dict(period, supplier=self.food))
        self.assertTrue(one and all("Épicerie" in r.supplier_name for r in one))

    def test_permissions_and_cards(self):
        from baby_care.baby_care_management.api import dashboard

        frappe.set_user(self.accountant)
        self.assertGreater(dashboard.purchases_this_year()["value"], 0)
        frappe.set_user(self.receptionist)
        doc = self._purchase(submit=False)
        with self.assertRaises(frappe.PermissionError):
            doc.submit()
        frappe.set_user(self.teacher)
        self.assertFalse(frappe.has_permission("Nursery Purchase", "read"))
        self.assertEqual(dashboard.purchases_this_year()["value"], 0)
        with self.assertRaises(frappe.PermissionError):
            frappe.get_list("Nursery Supplier")

    def test_purchase_desk(self):
        ws = frappe.get_doc("Workspace", "Nursery Purchases")
        self.assertEqual(ws.parent_page, "Baby Care Management")
        self.assertEqual({s.label for s in ws.shortcuts} >= {"New Purchase", "Suppliers", "Purchase Analysis"}, True)
        self.assertEqual(len(ws.number_cards), 5)
        self.assertTrue(frappe.db.exists("Dashboard", "Purchases Dashboard"))


class TestChildQR(BabyCareTestBase):
    """QR code of each child: content, image, print format, parent app, access."""

    def test_qr_content_and_image(self):
        import base64

        from baby_care.baby_care_management.utils import qr

        child = self.kids["Adam"]
        r = qr.get_child_qr(child)
        self.assertIn(f"ID: {child}", r["text"])
        self.assertIn("Adam", r["text"])
        self.assertIn("+21620111111", r["text"])            # primary parent's phone
        self.assertIn(f"/app/child/{child}", r["text"])
        self.assertTrue(base64.b64decode(r["image"].split(",", 1)[1]).startswith(b"\x89PNG"))
        doc = frappe.get_doc("Child", child)
        self.assertNotIn(doc.medical_notes or "§§", r["text"])   # no medical details in the code

    def test_id_card_print_format(self):
        html = frappe.get_print("Child", self.kids["Lina"], "Child ID Card", no_letterhead=1)
        self.assertIn("data:image/png;base64", html)
        self.assertIn(self.kids["Lina"], html)

    def test_parent_app_gets_qr_of_own_child_only(self):
        from baby_care.api import v1

        frappe.set_user("sara@babycare.demo")
        self.assertTrue(v1.child(self.kids["Adam"])["qr_code"].startswith("data:image/png;base64,"))
        with self.assertRaises((frappe.PermissionError, frappe.DoesNotExistError)):  # another family's child
            v1.child(self.kids["Omar"])
        outsider = _user("ut-qr-out@bc.test", ["Nursery Teacher"])
        frappe.set_user(outsider)
        from baby_care.baby_care_management.utils import qr

        with self.assertRaises(frappe.PermissionError):
            qr.get_child_qr(self.kids["Omar"])
