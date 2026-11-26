from __future__ import annotations

import frappe
from frappe import _

from clinic_hub.api import clean_choice, clean_link, require_roles
from clinic_hub.constants import ROLE_DOCTOR, ROLE_NURSE
from clinic_hub.services import encounters as svc
from clinic_hub.services import printing
from clinic_hub.services.timeline import log_access
from clinic_hub.utils.common import as_plain, ensure_not_stale

SCALAR = (
	"complaints",
	"examination_notes",
	"follow_up_date",
	"follow_up_notes",
	"certificate_from",
	"certificate_to",
	"certificate_remarks",
)
TABLES = {
	"vitals": ("recorded_at", *svc.VITAL_FIELDS, "notes"),
	"diagnoses": ("diagnosis", "icd_code", "is_primary", "notes"),
	"prescriptions": svc.PRESCRIPTION_FIELDS,
	"investigations": ("service", "test_template", "test_name", "instructions"),
	"procedures": ("service", "qty", "notes"),
}
NURSE_TABLES = ("vitals",)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_DOCTOR)
def start(appointment: str) -> dict:
	name = svc.create_from_appointment(clean_link("Clinic Appointment", appointment))
	return get_encounter(name)


@frappe.whitelist(methods=["GET"])
def get_encounter(name: str) -> dict:
	doc = frappe.get_doc("Clinic Encounter", clean_link("Clinic Encounter", name))
	doc.check_permission("read")
	log_access(doc.patient, "Read Encounter", doc.doctype, doc.name)
	data = as_plain(doc)
	data["history"] = svc.history(doc.patient)
	data["print_urls"] = {
		k: printing.print_url(k, doc.name) for k in ("prescription", "certificate", "summary")
	}
	return data


@frappe.whitelist(methods=["GET"])
def history(patient: str) -> dict:
	patient = clean_link("Clinic Patient", patient)
	frappe.get_doc("Clinic Patient", patient).check_permission("read")
	log_access(patient, "Read History", "Clinic Patient", patient)
	return svc.history(patient, limit=20)


@frappe.whitelist(methods=["POST"])
def save(name: str, data: dict | str, modified: str | None = None) -> dict:
	data = frappe.parse_json(data) or {}
	doc = frappe.get_doc("Clinic Encounter", clean_link("Clinic Encounter", name), for_update=True)
	doc.check_permission("write")
	ensure_not_stale(doc, modified)
	is_doctor = bool(set(frappe.get_roles()) & {ROLE_DOCTOR, "Clinic Admin", "System Manager"})
	if is_doctor:
		for key in SCALAR:
			if key in data:
				doc.set(key, data[key] or None)
	for table, fields in TABLES.items():
		if table in data and isinstance(data[table], list):
			if not is_doctor and table not in NURSE_TABLES:
				continue
			doc.set(table, [])
			for row in data[table][:200]:
				doc.append(table, {f: row.get(f) for f in fields if f in row})
	for key in ("prescription_template", "diagnosis_template"):
		if is_doctor and data.get(key):
			doc.set(
				key,
				clean_link(
					f"Clinic {'Prescription' if key.startswith('pres') else 'Diagnosis'} Template", data[key]
				),
			)
	doc.save()
	return get_encounter(doc.name)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_NURSE, ROLE_DOCTOR)
def record_vitals(appointment: str, vitals: dict | str) -> dict:
	"""Nurse vitals at check-in: creates the encounter shell if needed, touches only the vitals table."""
	vitals = frappe.parse_json(vitals) or {}
	appt = frappe.get_doc("Clinic Appointment", clean_link("Clinic Appointment", appointment))
	appt.check_permission("read")
	if appt.encounter:
		doc = frappe.get_doc("Clinic Encounter", appt.encounter)
	else:
		doc = frappe.get_doc(
			{
				"doctype": "Clinic Encounter",
				"appointment": appt.name,
				"patient": appt.patient,
				"practitioner": appt.practitioner,
				"encounter_date": appt.appointment_date,
				"company": appt.company,
				"branch": appt.branch,
			}
		)
	doc.append("vitals", {f: vitals.get(f) for f in TABLES["vitals"] if f in vitals})
	doc.save() if not doc.is_new() else doc.insert()
	if not appt.encounter:
		appt.db_set("encounter", doc.name, update_modified=False)
	return {"encounter": doc.name, "vitals": [v.as_dict() for v in doc.vitals]}


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_DOCTOR)
def repeat_prescription(name: str, source: str, modified: str | None = None) -> dict:
	doc = frappe.get_doc("Clinic Encounter", clean_link("Clinic Encounter", name), for_update=True)
	doc.check_permission("write")
	ensure_not_stale(doc, modified)
	svc.repeat_prescription(doc, clean_link("Clinic Encounter", source))
	doc.save()
	return get_encounter(doc.name)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_DOCTOR)
def complete(name: str, modified: str | None = None) -> dict:
	svc.complete(clean_link("Clinic Encounter", name), modified)
	return get_encounter(name)


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_DOCTOR)
def templates() -> dict:
	return {
		"prescription": frappe.get_list(
			"Clinic Prescription Template", fields=["name", "practitioner"], limit_page_length=500
		),
		"diagnosis": frappe.get_list(
			"Clinic Diagnosis Template", fields=["name", "practitioner"], limit_page_length=500
		),
	}


@frappe.whitelist(methods=["GET"])
def download_pdf(kind: str, name: str) -> None:
	clean_choice(kind, tuple(printing.PRINT_FORMATS), "kind")
	filename, content = printing.render_pdf(kind, str(name)[:140])
	frappe.local.response.filename = filename
	frappe.local.response.filecontent = content
	frappe.local.response.type = "pdf"
