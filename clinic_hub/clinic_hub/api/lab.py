from __future__ import annotations

import frappe
from frappe import _

from clinic_hub.api import clean_choice, clean_limit, clean_link, require_roles
from clinic_hub.constants import ROLE_DOCTOR, ROLE_LAB
from clinic_hub.services import lab
from clinic_hub.utils.common import as_plain, ensure_not_stale, require_feature

ORDER_STATUSES = ("Ordered", "Sample Collected", "In Progress", "Completed", "Cancelled")


@frappe.whitelist(methods=["GET"])
def list_orders(
	status: str | None = None, patient: str | None = None, limit: int | None = None
) -> list[dict]:
	require_feature("enable_lab", "Lab")
	filters = {}
	if status:
		filters["status"] = clean_choice(status, ORDER_STATUSES, "status")
	if patient:
		filters["patient"] = clean_link("Clinic Patient", patient)
	orders = frappe.get_list(
		"Clinic Lab Order",
		filters=filters,
		fields=[
			"name",
			"patient",
			"patient_name",
			"practitioner",
			"order_date",
			"status",
			"sample_status",
			"sales_invoice",
			"modified",
		],
		order_by="order_date desc, creation desc",
		limit_page_length=clean_limit(limit, 100, 500),
	)
	if orders:
		tests = frappe.get_all(
			"Clinic Lab Order Test",
			filters={"parent": ("in", [o.name for o in orders]), "parenttype": "Clinic Lab Order"},
			fields=["parent", "test_template", "result"],
		)
		by_parent: dict[str, list] = {}
		for t in tests:
			by_parent.setdefault(t.parent, []).append(t)
		for o in orders:
			o["tests"] = by_parent.get(o.name, [])
	return orders


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_DOCTOR, ROLE_LAB)
def create_order(
	patient: str, tests: list | str, encounter: str | None = None, appointment: str | None = None
) -> dict:
	require_feature("enable_lab", "Lab")
	tests = frappe.parse_json(tests) or []
	doc = frappe.get_doc(
		{
			"doctype": "Clinic Lab Order",
			"patient": clean_link("Clinic Patient", patient),
			"encounter": clean_link("Clinic Encounter", encounter, required=False),
			"appointment": clean_link("Clinic Appointment", appointment, required=False),
			"practitioner": frappe.db.get_value("Clinic Practitioner", {"user": frappe.session.user}, "name"),
			"tests": [{"test_template": clean_link("Clinic Lab Test Template", t)} for t in tests[:50]],
		}
	).insert()
	return as_plain(doc)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_LAB)
def collect_sample(order: str) -> dict:
	lab.collect_sample(clean_link("Clinic Lab Order", order))
	return as_plain(frappe.get_doc("Clinic Lab Order", order))


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_LAB)
def start_result(order: str, test_template: str) -> dict:
	name = lab.create_result(
		clean_link("Clinic Lab Order", order), clean_link("Clinic Lab Test Template", test_template)
	)
	return as_plain(frappe.get_doc("Clinic Lab Result", name))


@frappe.whitelist(methods=["GET"])
def get_result(name: str) -> dict:
	doc = frappe.get_doc("Clinic Lab Result", clean_link("Clinic Lab Result", name))
	doc.check_permission("read")
	return as_plain(doc)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_LAB)
def save_result(
	name: str, values: dict | str, remarks: str | None = None, modified: str | None = None
) -> dict:
	values = frappe.parse_json(values) or {}
	doc = frappe.get_doc("Clinic Lab Result", clean_link("Clinic Lab Result", name), for_update=True)
	doc.check_permission("write")
	ensure_not_stale(doc, modified)
	if doc.status == "Verified":
		frappe.throw(_("Verified results cannot be changed"))
	for item in doc.result_items:
		if item.parameter in values:
			item.value = str(values[item.parameter])[:140]
	if remarks is not None:
		doc.remarks = remarks[:2000]
	doc.save()
	return as_plain(doc)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_LAB)
def verify(name: str) -> dict:
	lab.verify(clean_link("Clinic Lab Result", name))
	return get_result(name)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_LAB, "Receptionist", "Clinic Accountant")
def bill(order: str) -> dict:
	return {"sales_invoice": lab.bill_order(clean_link("Clinic Lab Order", order))}


@frappe.whitelist(methods=["GET"])
def templates() -> list[dict]:
	return frappe.get_list(
		"Clinic Lab Test Template",
		filters={"is_active": 1},
		fields=["name", "sample_type", "service"],
		limit_page_length=1000,
	)
