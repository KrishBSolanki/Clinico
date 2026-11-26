"""Lab orders, samples, results, verification and billing."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime

from clinic_hub.services import rules
from clinic_hub.utils.common import require_feature


def orders_from_encounter(enc) -> str | None:
	rows = [r for r in enc.investigations if r.test_template and not r.lab_order]
	if not rows:
		return None
	order = frappe.get_doc(
		{
			"doctype": "Clinic Lab Order",
			"patient": enc.patient,
			"practitioner": enc.practitioner,
			"encounter": enc.name,
			"appointment": enc.appointment,
			"company": enc.company,
			"tests": [{"test_template": r.test_template} for r in rows],
		}
	).insert(ignore_permissions=True)
	for r in rows:
		frappe.db.set_value(
			"Clinic Investigation Order", r.name, "lab_order", order.name, update_modified=False
		)
	return order.name


def collect_sample(order_name: str) -> None:
	require_feature("enable_lab", "Lab")
	order = frappe.get_doc("Clinic Lab Order", order_name)
	order.check_permission("write")
	order.sample_status = "Collected"
	order.sample_collected_at = now_datetime()
	if order.status == "Ordered":
		order.status = "Sample Collected"
	order.save()


def create_result(order_name: str, test_template: str) -> str:
	order = frappe.get_doc("Clinic Lab Order", order_name)
	order.check_permission("write")
	row = next((t for t in order.tests if t.test_template == test_template), None)
	if not row:
		frappe.throw(_("Test {0} is not part of order {1}").format(test_template, order_name))
	if row.result and frappe.db.exists("Clinic Lab Result", row.result):
		return row.result
	template = frappe.get_doc("Clinic Lab Test Template", test_template)
	result = frappe.get_doc(
		{
			"doctype": "Clinic Lab Result",
			"lab_order": order.name,
			"test_template": test_template,
			"result_items": [
				{
					"parameter": p.parameter,
					"uom": p.uom,
					"normal_min": p.normal_min,
					"normal_max": p.normal_max,
					"normal_text": p.normal_text,
				}
				for p in template.parameters
			],
		}
	).insert()
	frappe.db.set_value("Clinic Lab Order Test", row.name, "result", result.name, update_modified=False)
	if order.status in ("Ordered", "Sample Collected"):
		frappe.db.set_value("Clinic Lab Order", order.name, "status", "In Progress")
	return result.name


def flag_result(doc) -> None:
	for item in doc.result_items:
		item.flag = rules.lab_flag(item.value, item.normal_min, item.normal_max, item.normal_text)


def verify(result_name: str) -> None:
	from clinic_hub.services import notifications

	result = frappe.get_doc("Clinic Lab Result", result_name)
	result.check_permission("write")
	if not any(i.value not in (None, "") for i in result.result_items):
		frappe.throw(_("Enter at least one result value before verifying"))
	result.status = "Verified"
	result.verified_by = frappe.session.user
	result.verified_on = now_datetime()
	result.visible_to_patient = 1
	result.save()
	order = frappe.get_doc("Clinic Lab Order", result.lab_order)
	statuses = [
		frappe.db.get_value("Clinic Lab Result", t.result, "status") if t.result else None
		for t in order.tests
	]
	if all(s == "Verified" for s in statuses):
		frappe.db.set_value("Clinic Lab Order", order.name, "status", "Completed")
	notifications.notify("lab_result_ready", result)


def bill_order(order_name: str) -> str | None:
	"""One invoice per lab order; locked and idempotent like appointment invoices."""
	from clinic_hub.services.billing import add_line, finalize, new_invoice

	row = frappe.db.get_value(
		"Clinic Lab Order", order_name, ["sales_invoice", "patient", "company"], as_dict=True, for_update=True
	)
	if row.sales_invoice and frappe.db.get_value("Sales Invoice", row.sales_invoice, "docstatus") in (0, 1):
		return row.sales_invoice
	order = frappe.get_doc("Clinic Lab Order", order_name)
	si = new_invoice(patient=order.patient, company=order.company, branch=None, department=None)
	si.clinic_lab_order = order.name
	for t in order.tests:
		item = t.item or (frappe.db.get_value("Clinic Service", t.service, "item") if t.service else None)
		if item:
			add_line(si, item_code=item)
	if not si.items:
		return None
	si.set_missing_values()
	si.calculate_taxes_and_totals()
	name = finalize(si)
	frappe.db.set_value("Clinic Lab Order", order_name, "sales_invoice", name, update_modified=False)
	return name
