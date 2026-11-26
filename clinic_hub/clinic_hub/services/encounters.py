"""Consultation workflow: create from a checked-in appointment, prefill, templates, complete."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime, nowdate

from clinic_hub.constants import CHECKED_IN, IN_CONSULTATION
from clinic_hub.exceptions import InvalidTransitionError
from clinic_hub.services import rules

PRESCRIPTION_FIELDS = (
	"drug_item",
	"drug_name",
	"dosage",
	"frequency",
	"duration",
	"quantity",
	"instructions",
)
VITAL_FIELDS = (
	"bp_systolic",
	"bp_diastolic",
	"pulse",
	"temperature",
	"spo2",
	"respiratory_rate",
	"height_cm",
	"weight_kg",
)


def last_encounter(patient: str, exclude: str | None = None) -> str | None:
	filters = {"patient": patient}
	if exclude:
		filters["name"] = ("!=", exclude)
	rows = frappe.get_all(
		"Clinic Encounter",
		filters=filters,
		order_by="encounter_date desc, creation desc",
		limit=1,
		pluck="name",
	)
	return rows[0] if rows else None


def create_from_appointment(appointment: str) -> str:
	appt = frappe.get_doc("Clinic Appointment", appointment, for_update=True)
	appt.check_permission("read")
	if appt.encounter and frappe.db.exists("Clinic Encounter", appt.encounter):
		return appt.encounter
	if appt.status not in (CHECKED_IN, IN_CONSULTATION):
		frappe.throw(_("Check the patient in before starting the consultation"), InvalidTransitionError)

	enc = frappe.new_doc("Clinic Encounter")
	enc.update(
		{
			"appointment": appt.name,
			"patient": appt.patient,
			"practitioner": appt.practitioner,
			"encounter_date": nowdate(),
			"company": appt.company,
			"branch": appt.branch,
		}
	)
	previous = last_encounter(appt.patient)
	if previous:
		vitals = frappe.get_all(
			"Clinic Vital Sign",
			filters={"parent": previous, "parenttype": "Clinic Encounter"},
			fields=list(VITAL_FIELDS),
			order_by="idx desc",
			limit=1,
		)
		if vitals:
			enc.append(
				"vitals",
				{
					**vitals[0],
					"recorded_at": now_datetime(),
					"notes": _("Carried forward from {0}").format(previous),
				},
			)
	enc.insert()
	appt.db_set("encounter", enc.name, update_modified=False)
	if appt.status == CHECKED_IN:
		from clinic_hub.services.appointments import transition

		transition(appt.name, "Start Consultation", ignore_permissions=False)
	return enc.name


def history(patient: str, limit: int = 5) -> dict:
	"""Patient background for the consultation workspace."""
	p = frappe.get_doc("Clinic Patient", patient)
	encounters = frappe.get_all(
		"Clinic Encounter",
		filters={"patient": patient},
		fields=["name", "encounter_date", "practitioner_name", "status", "complaints"],
		order_by="encounter_date desc",
		limit=limit,
	)
	names = [e.name for e in encounters]
	diagnoses = (
		frappe.get_all(
			"Clinic Encounter Diagnosis",
			filters={"parent": ("in", names), "parenttype": "Clinic Encounter"},
			fields=["parent", "diagnosis", "icd_code"],
		)
		if names
		else []
	)
	prescriptions = (
		frappe.get_all(
			"Clinic Prescription Item",
			filters={"parent": ("in", names), "parenttype": "Clinic Encounter"},
			fields=["parent", "drug_name", "dosage", "frequency", "duration"],
		)
		if names
		else []
	)
	return {
		"allergies": [a.as_dict() for a in p.allergies],
		"conditions": [c.as_dict() for c in p.chronic_conditions],
		"encounters": encounters,
		"diagnoses": diagnoses,
		"prescriptions": prescriptions,
	}


def apply_prescription_template(enc, template: str) -> None:
	t = frappe.get_doc("Clinic Prescription Template", template)
	for row in t.items:
		enc.append("prescriptions", {f: row.get(f) for f in PRESCRIPTION_FIELDS})


def apply_diagnosis_template(enc, template: str) -> None:
	t = frappe.get_doc("Clinic Diagnosis Template", template)
	for row in t.diagnoses:
		enc.append(
			"diagnoses", {"diagnosis": row.diagnosis, "icd_code": row.icd_code, "is_primary": row.is_primary}
		)


def repeat_prescription(enc, source_encounter: str) -> None:
	src = frappe.get_doc("Clinic Encounter", source_encounter)
	src.check_permission("read")
	if src.patient != enc.patient:
		frappe.throw(_("Can only repeat a prescription from the same patient"))
	for row in src.prescriptions:
		enc.append("prescriptions", {f: row.get(f) for f in PRESCRIPTION_FIELDS})


def compute_vitals(enc) -> None:
	for row in enc.vitals:
		row.bmi = rules.bmi(row.height_cm, row.weight_kg)
		row.recorded_at = row.recorded_at or now_datetime()
		row.recorded_by = row.recorded_by or frappe.session.user


def complete(encounter: str, client_modified: str | None = None) -> None:
	from clinic_hub.services import notifications
	from clinic_hub.services.appointments import transition
	from clinic_hub.utils.common import ensure_not_stale, feature_enabled

	enc = frappe.get_doc("Clinic Encounter", encounter, for_update=True)
	enc.check_permission("write")
	ensure_not_stale(enc, client_modified)
	enc.status = "Completed"
	enc.save()
	if feature_enabled("enable_lab"):
		from clinic_hub.services.lab import orders_from_encounter

		orders_from_encounter(enc)
	if enc.appointment:
		status = frappe.db.get_value("Clinic Appointment", enc.appointment, "status")
		if status in (CHECKED_IN, IN_CONSULTATION):
			transition(enc.appointment, "Complete")
	if enc.prescriptions:
		notifications.notify("prescription_ready", enc)
