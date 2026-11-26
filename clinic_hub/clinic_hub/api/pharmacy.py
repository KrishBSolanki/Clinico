from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from clinic_hub.api import clean_choice, clean_limit, clean_link, require_roles
from clinic_hub.constants import ROLE_PHARMACIST
from clinic_hub.services import pharmacy
from clinic_hub.utils.common import require_feature, settings


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_PHARMACIST)
def pending_prescriptions(limit: int | None = None) -> list[dict]:
	require_feature("enable_pharmacy", "Pharmacy")
	encounters = frappe.get_list(
		"Clinic Encounter",
		filters={"status": "Completed"},
		fields=["name", "patient", "patient_name", "practitioner_name", "encounter_date"],
		order_by="encounter_date desc",
		limit_page_length=clean_limit(limit, 100, 500),
	)
	if not encounters:
		return []
	rows = frappe.get_all(
		"Clinic Prescription Item",
		filters={"parent": ("in", [e.name for e in encounters]), "parenttype": "Clinic Encounter"},
		fields=[
			"name",
			"parent",
			"drug_item",
			"drug_name",
			"dosage",
			"frequency",
			"duration",
			"quantity",
			"dispensed_qty",
		],
	)
	by_parent: dict[str, list] = {}
	for r in rows:
		if flt(r.quantity) == 0 or flt(r.dispensed_qty) < flt(r.quantity):
			by_parent.setdefault(r.parent, []).append(r)
	return [{**e, "items": by_parent[e.name]} for e in encounters if e.name in by_parent]


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_PHARMACIST)
def batches(item_code: str, warehouse: str | None = None) -> list[dict]:
	item_code = clean_link("Item", item_code)
	batch_filters = {"item": item_code, "disabled": 0, "batch_qty": (">", 0)}
	rows = frappe.get_all(
		"Batch",
		filters=batch_filters,
		fields=["name", "expiry_date", "batch_qty"],
		order_by="expiry_date asc",
		limit=100,
	)
	today = nowdate()
	for r in rows:
		r["expired"] = bool(r.expiry_date and str(r.expiry_date) < today)
	return rows


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_PHARMACIST)
def create_dispense(
	encounter: str | None,
	patient: str,
	items: list | str,
	warehouse: str | None = None,
	mode: str | None = None,
) -> dict:
	require_feature("enable_pharmacy", "Pharmacy")
	items = frappe.parse_json(items) or []
	if not isinstance(items, list) or not items:
		frappe.throw(_("Add at least one item"))
	doc = frappe.get_doc(
		{
			"doctype": "Clinic Dispense",
			"encounter": clean_link("Clinic Encounter", encounter, required=False),
			"patient": clean_link("Clinic Patient", patient),
			"warehouse": clean_link("Warehouse", warehouse or settings().default_warehouse, "warehouse"),
			"dispense_mode": clean_choice(mode, ("Delivery Note", "Stock Entry"), "mode", "Delivery Note"),
			"company": settings().default_company,
			"items": [
				{
					"item_code": clean_link("Item", i.get("item_code")),
					"batch_no": clean_link("Batch", i.get("batch_no"), required=False),
					"qty": flt(i.get("qty")),
					"rate": flt(i.get("rate")) or None,
					"prescription_row": (i.get("prescription_row") or "")[:140] or None,
				}
				for i in items[:100]
			],
		}
	)
	doc.insert()
	ref = pharmacy.dispense(doc.name)
	return {"dispense": doc.name, "stock_document": ref}


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_PHARMACIST)
def alerts() -> dict:
	require_feature("enable_pharmacy", "Pharmacy")
	return {"low_stock": pharmacy.low_stock(), "near_expiry": pharmacy.near_expiry()}
