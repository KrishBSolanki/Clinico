"""Shared fixtures for integration tests (bench --site <site> run-tests --app clinic_hub)."""

from __future__ import annotations

import datetime as dt

import frappe
from frappe.utils import add_days, getdate, nowdate

try:
	from frappe.tests import IntegrationTestCase
except ImportError:  # older Frappe
	from frappe.tests.utils import FrappeTestCase as IntegrationTestCase

COMPANY = "_Clinic Test Company"
ABBR = "_CTC"
PRICE_LIST = "_Clinic Test Selling"


def next_weekday(weekday: int = 0, weeks_ahead: int = 1) -> dt.date:
	"""A future date on the given weekday (0 = Monday), always at least a week out."""
	today = getdate(nowdate())
	return today + dt.timedelta(days=(weekday - today.weekday()) % 7 + 7 * weeks_ahead)


def _root(doctype: str, name: str, parent_field: str) -> None:
	if not frappe.db.exists(doctype, name):
		frappe.get_doc(
			{"doctype": doctype, frappe.scrub(doctype) + "_name": name, "is_group": 1, parent_field: ""}
		).insert(ignore_permissions=True)


def ensure_setup() -> None:
	"""Company, accounts, price list and Clinic Settings. Idempotent and committed."""
	if not frappe.db.exists("Company", COMPANY):
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": COMPANY,
				"abbr": ABBR,
				"default_currency": "INR",
				"country": "India",
				"chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	_root("Customer Group", "All Customer Groups", "parent_customer_group")
	_root("Territory", "All Territories", "parent_territory")
	_root("Item Group", "All Item Groups", "parent_item_group")
	_root("Supplier Group", "All Supplier Groups", "parent_supplier_group")
	if not frappe.db.exists("Item Group", "Clinic Services"):
		frappe.get_doc(
			{
				"doctype": "Item Group",
				"item_group_name": "Clinic Services",
				"parent_item_group": "All Item Groups",
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Price List", PRICE_LIST):
		frappe.get_doc(
			{
				"doctype": "Price List",
				"price_list_name": PRICE_LIST,
				"selling": 1,
				"currency": "INR",
				"enabled": 1,
			}
		).insert(ignore_permissions=True)
	if not frappe.db.exists("Mode of Payment", "Cash"):
		frappe.get_doc(
			{"doctype": "Mode of Payment", "mode_of_payment": "Cash", "type": "Cash", "enabled": 1}
		).insert(ignore_permissions=True)
	cash = frappe.db.get_value("Company", COMPANY, "default_cash_account")
	mop = frappe.get_doc("Mode of Payment", "Cash")
	if cash and not any(a.company == COMPANY for a in mop.accounts):
		mop.append("accounts", {"company": COMPANY, "default_account": cash})
		mop.save(ignore_permissions=True)

	company = frappe.db.get_value(
		"Company",
		COMPANY,
		["default_income_account", "default_receivable_account", "cost_center"],
		as_dict=True,
	)
	s = frappe.get_single("Clinic Settings")
	s.update(
		{
			"default_company": COMPANY,
			"default_price_list": PRICE_LIST,
			"default_income_account": company.default_income_account,
			"default_receivable_account": company.default_receivable_account,
			"default_cost_center": company.cost_center,
			"service_item_group": "Clinic Services",
			"customer_group": "All Customer Groups",
			"territory": "All Territories",
			"supplier_group": "All Supplier Groups",
			"invoice_trigger": "On Completed",
			"submit_invoice": 1,
			"refund_mode": "Credit Note",
			"allow_overbooking": 1,
			"patient_dedupe_rule": "Mobile + Date of Birth",
			"cancellation_window_hours": 4,
			"enable_lab": 1,
			"enable_pharmacy": 1,
			"enable_packages": 1,
			"enable_public_booking": 1,
			"enable_portal": 1,
		}
	)
	s.flags.ignore_mandatory = True
	s.save(ignore_permissions=True)
	frappe.db.commit()


def make_patient(first_name: str = "Test", mobile: str | None = None, dob: str = "1990-01-01", **kw):
	mobile = mobile or "9" + frappe.generate_hash(length=9).translate(str.maketrans("abcdef", "123456"))[:9]
	return frappe.get_doc(
		{
			"doctype": "Clinic Patient",
			"first_name": first_name,
			"last_name": "Patient",
			"mobile": mobile,
			"dob": dob,
			"consent_data_use": 1,
			**kw,
		}
	).insert(ignore_permissions=True)


def make_service(name: str = "_Test Consultation", price: float = 500, kind: str = "Consultation"):
	if frappe.db.exists("Clinic Service", name):
		return frappe.get_doc("Clinic Service", name)
	return frappe.get_doc(
		{
			"doctype": "Clinic Service",
			"service_name": name,
			"service_type": kind,
			"duration_minutes": 15,
			"default_price": price,
		}
	).insert(ignore_permissions=True)


def make_practitioner(
	name: str | None = None,
	kind: str = "Employee",
	fee: float = 500,
	follow_up_fee: float = 0,
	max_overbook: int = 0,
	**kw,
):
	name = name or f"_Dr {frappe.generate_hash(length=6)}"
	doc = frappe.get_doc(
		{
			"doctype": "Clinic Practitioner",
			"practitioner_name": name,
			"practitioner_type": kind,
			"consultation_fee": fee,
			"follow_up_fee": follow_up_fee,
			"follow_up_validity_days": 7,
			"company": COMPANY,
			**kw,
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Clinic Practitioner Schedule",
			"practitioner": doc.name,
			"valid_from": add_days(nowdate(), -1),
			"slots": [
				{
					"weekday": d,
					"start_time": "09:00:00",
					"end_time": "12:00:00",
					"slot_minutes": 15,
					"max_overbook": max_overbook,
				}
				for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
			],
		}
	).insert(ignore_permissions=True)
	return doc


def book(
	patient: str, practitioner: str, date=None, time: str = "09:00:00", service: str | None = None, **kw
):
	from clinic_hub.services.appointments import book as svc_book

	return svc_book(
		{
			"patient": patient,
			"practitioner": practitioner,
			"appointment_date": date or next_weekday(),
			"start_time": time,
			"service": service,
			**kw,
		},
		ignore_permissions=True,
	)


def make_user(email: str, roles: list[str]) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"user_type": "System User",
			}
		).insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	user.add_roles(*roles)
	return email


class ClinicTestCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		ensure_setup()
		frappe.flags.clinic_mute = True

	@classmethod
	def tearDownClass(cls):
		frappe.flags.clinic_mute = False
		frappe.set_user("Administrator")
		super().tearDownClass()

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()
