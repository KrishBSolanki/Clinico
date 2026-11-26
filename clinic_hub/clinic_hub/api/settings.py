from __future__ import annotations

import frappe

from clinic_hub.api import require_roles
from clinic_hub.constants import ROLE_ADMIN
from clinic_hub.utils.common import ensure_not_stale

DOCTYPE = "Clinic Settings"


def _fields() -> list[str]:
	meta = frappe.get_meta(DOCTYPE)
	return [
		df.fieldname
		for df in meta.fields
		if df.fieldtype not in ("Section Break", "Column Break", "Tab Break")
	]


@frappe.whitelist(methods=["GET"])
def get_settings() -> dict:
	doc = frappe.get_doc(DOCTYPE)
	doc.check_permission("read")
	meta = frappe.get_meta(DOCTYPE)
	return {
		"values": {f: doc.get(f) for f in _fields()} | {"modified": str(doc.modified)},
		"fields": [
			{
				"fieldname": df.fieldname,
				"fieldtype": df.fieldtype,
				"label": df.label,
				"options": df.options,
				"description": df.description,
			}
			for df in meta.fields
		],
		"can_write": doc.has_permission("write"),
	}


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def save_settings(data: dict | str, modified: str | None = None) -> dict:
	data = frappe.parse_json(data) or {}
	doc = frappe.get_doc(DOCTYPE)
	doc.check_permission("write")
	ensure_not_stale(doc, modified)
	allowed = set(_fields())
	for key, value in data.items():
		if key in allowed:
			doc.set(key, value)
	doc.save()
	return get_settings()
