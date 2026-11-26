from __future__ import annotations

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.query_builder.functions import Sum
from frappe.utils import cint

from clinic_hub.api import clean_date, clean_limit, clean_link, require_roles
from clinic_hub.constants import ROLE_RECEPTIONIST
from clinic_hub.services import timeline
from clinic_hub.utils.common import as_plain, ensure_not_stale
from clinic_hub.utils.masking import normalize_mobile

EDITABLE = (
	"first_name",
	"last_name",
	"gender",
	"dob",
	"mobile",
	"email",
	"blood_group",
	"branch",
	"address_line1",
	"address_line2",
	"city",
	"state",
	"pincode",
	"country",
	"emergency_contact_name",
	"emergency_contact_phone",
	"id_type",
	"id_number",
	"consent_data_use",
	"consent_sms",
	"consent_whatsapp",
	"consent_email",
	"status",
)
SEARCH_FIELDS = ["name", "full_name", "mobile", "gender", "dob", "age", "status", "image"]


@frappe.whitelist(methods=["GET"])
def search(query: str, limit: int | None = None) -> list[dict]:
	"""Global search. Indexed prefix matches on name, mobile and full name; permission rules apply."""
	q = (query or "").strip()
	if len(q) < 2:
		return []
	if len(q) > 60:
		frappe.throw(_("Search text is too long"))
	limit = clean_limit(limit, 15, 50)
	digits = normalize_mobile(q)
	or_filters = [["full_name", "like", f"{q}%"], ["full_name", "like", f"% {q}%"], ["name", "like", f"{q}%"]]
	if len(digits) >= 4:
		or_filters.append(["mobile", "like", f"%{digits}%"])
	return frappe.get_list(
		"Clinic Patient",
		or_filters=or_filters,
		fields=SEARCH_FIELDS,
		limit_page_length=limit,
		order_by="modified desc",
	)


@frappe.whitelist(methods=["GET"])
def list_patients(
	start: int = 0, limit: int | None = None, status: str | None = None, query: str | None = None
) -> dict:
	filters = {}
	if status in ("Active", "Disabled"):
		filters["status"] = status
	or_filters = None
	if query:
		or_filters = [
			["full_name", "like", f"%{query[:60]}%"],
			["mobile", "like", f"%{query[:20]}%"],
			["name", "like", f"%{query[:40]}%"],
		]
	rows = frappe.get_list(
		"Clinic Patient",
		filters=filters,
		or_filters=or_filters,
		fields=[*SEARCH_FIELDS, "modified", "customer"],
		start=max(cint(start), 0),
		limit_page_length=clean_limit(limit, 100, 500),
		order_by="modified desc",
	)
	return {"rows": rows, "start": cint(start)}


@frappe.whitelist(methods=["GET"])
def get_patient(name: str) -> dict:
	doc = frappe.get_doc("Clinic Patient", clean_link("Clinic Patient", name))
	doc.check_permission("read")
	data = as_plain(doc)
	data["can_view_id"] = doc.has_permlevel_access_to("id_number")
	si = DocType("Sales Invoice")
	if frappe.has_permission("Sales Invoice", "read") or set(frappe.get_roles()) & {
		"Receptionist",
		"Clinic Admin",
		"Clinic Accountant",
	}:
		row = (
			frappe.qb.from_(si)
			.select(Sum(si.outstanding_amount).as_("outstanding"))
			.where((si.clinic_patient == doc.name) & (si.docstatus == 1))
		).run(as_dict=True)
		data["outstanding_amount"] = (row[0].outstanding if row else 0) or 0
	return data


def _apply(doc, data: dict) -> None:
	for key in EDITABLE:
		if key in data:
			doc.set(key, data[key] if data[key] != "" else None)
	if data.get("dob"):
		doc.dob = clean_date(data["dob"], "dob")
	for table, fields in (
		("allergies", ("allergen", "reaction", "severity", "notes")),
		("chronic_conditions", ("condition", "since", "notes")),
	):
		if table in data and isinstance(data[table], list):
			doc.set(table, [])
			for row in data[table][:100]:
				doc.append(table, {f: row.get(f) for f in fields})


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_RECEPTIONIST)
def create_patient(data: dict | str) -> dict:
	data = frappe.parse_json(data)
	if not isinstance(data, dict) or not data.get("first_name"):
		frappe.throw(_("First name is required"))
	doc = frappe.new_doc("Clinic Patient")
	_apply(doc, data)
	doc.insert()
	return get_patient(doc.name)


@frappe.whitelist(methods=["POST"])
def update_patient(name: str, data: dict | str, modified: str | None = None) -> dict:
	data = frappe.parse_json(data)
	doc = frappe.get_doc("Clinic Patient", clean_link("Clinic Patient", name), for_update=True)
	doc.check_permission("write")
	ensure_not_stale(doc, modified)
	_apply(doc, data)
	doc.save()
	return get_patient(doc.name)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_RECEPTIONIST)
def set_status(name: str, status: str, modified: str | None = None) -> dict:
	if status not in ("Active", "Disabled"):
		frappe.throw(_("Invalid status"))
	return update_patient(name, {"status": status}, modified)


@frappe.whitelist(methods=["GET"])
def get_timeline(name: str, limit: int | None = None) -> list[dict]:
	doc = frappe.get_doc("Clinic Patient", clean_link("Clinic Patient", name))
	doc.check_permission("read")
	return timeline.get_timeline(doc.name, clean_limit(limit, 200, 500))
