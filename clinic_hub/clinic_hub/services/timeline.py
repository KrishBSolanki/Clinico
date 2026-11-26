"""Patient timeline and the access audit trail (DPDP accountability)."""

from __future__ import annotations

import frappe
from frappe.utils import now_datetime


def log_access(
	patient: str, action: str, reference_doctype: str | None = None, reference_name: str | None = None
) -> None:
	frappe.get_doc(
		{
			"doctype": "Clinic Access Log",
			"user": frappe.session.user,
			"patient": patient,
			"action": action,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"accessed_on": now_datetime(),
			"ip_address": getattr(frappe.local, "request_ip", None),
		}
	).insert(ignore_permissions=True)


def get_timeline(patient: str, limit: int = 200) -> list[dict]:
	"""Chronological view. Each source uses frappe.get_list, so permission rules apply per row."""
	items: list[dict] = []

	def add(kind, rows, date_field, title_fn, status_field="status"):
		for r in rows:
			items.append(
				{
					"kind": kind,
					"doctype": r.get("_doctype"),
					"name": r.name,
					"date": str(r.get(date_field) or r.get("creation")),
					"title": title_fn(r),
					"status": r.get(status_field),
				}
			)

	def fetch(doctype, fields, filters):
		try:
			rows = frappe.get_list(
				doctype,
				filters=filters,
				fields=["name", "creation", *fields],
				limit_page_length=limit,
				order_by="creation desc",
			)
		except frappe.PermissionError:
			return []
		for r in rows:
			r["_doctype"] = doctype
		return rows

	add(
		"appointment",
		fetch(
			"Clinic Appointment",
			["appointment_date", "start_time", "practitioner_name", "status"],
			{"patient": patient},
		),
		"appointment_date",
		lambda r: f"{r.practitioner_name} · {str(r.start_time)[:5]}",
	)
	add(
		"encounter",
		fetch("Clinic Encounter", ["encounter_date", "practitioner_name", "status"], {"patient": patient}),
		"encounter_date",
		lambda r: f"Consultation · {r.practitioner_name}",
	)
	add(
		"lab",
		fetch("Clinic Lab Order", ["order_date", "status"], {"patient": patient}),
		"order_date",
		lambda r: "Lab order",
	)
	add(
		"lab_result",
		fetch("Clinic Lab Result", ["test_template", "status", "verified_on"], {"patient": patient}),
		"verified_on",
		lambda r: f"Result · {r.test_template}",
	)
	add(
		"invoice",
		fetch(
			"Sales Invoice",
			["posting_date", "grand_total", "outstanding_amount", "status"],
			{"clinic_patient": patient, "docstatus": ("<", 2)},
		),
		"posting_date",
		lambda r: f"Invoice {r.name} · {r.grand_total}",
	)
	add(
		"dispense",
		fetch("Clinic Dispense", ["posting_date", "status"], {"patient": patient}),
		"posting_date",
		lambda r: "Medicines dispensed",
	)
	for f in frappe.get_all(
		"File",
		filters={"attached_to_doctype": "Clinic Patient", "attached_to_name": patient},
		fields=["name", "file_name", "creation", "file_url", "is_private"],
		limit=limit,
	):
		items.append(
			{
				"kind": "file",
				"doctype": "File",
				"name": f.name,
				"date": str(f.creation),
				"title": f.file_name,
				"status": None,
				"url": f.file_url,
			}
		)
	items.sort(key=lambda i: i["date"], reverse=True)
	log_access(patient, "Read Timeline", "Clinic Patient", patient)
	return items[:limit]
