"""Row-level rules (section 8). Used by list views, reports, get_list and API calls alike.

Broad operational roles (Clinic Admin, Receptionist, Nurse, Lab Technician, Pharmacist,
Clinic Accountant) are governed by DocPerm. A user whose only clinical role is Doctor
is limited to their own appointments and their own patients. Portal users see only
their own patient record.
"""

from __future__ import annotations

import frappe

from clinic_hub.constants import (
	DESK_ROLES,
	ROLE_ACCOUNTANT,
	ROLE_ADMIN,
	ROLE_DOCTOR,
	ROLE_LAB,
	ROLE_NURSE,
	ROLE_PHARMACIST,
	ROLE_PORTAL,
	ROLE_RECEPTIONIST,
)

PRIVILEGED = {"Administrator", "System Manager", ROLE_ADMIN}
OPERATIONAL = {ROLE_RECEPTIONIST, ROLE_NURSE, ROLE_LAB, ROLE_PHARMACIST, ROLE_ACCOUNTANT}


def _roles(user: str) -> set[str]:
	return set(frappe.get_roles(user))


def _scope(user: str | None) -> tuple[str, str | None]:
	"""('all', None) | ('doctor', practitioner) | ('portal', patient) | ('none', None)."""
	user = user or frappe.session.user
	if user == "Administrator":
		return "all", None
	roles = _roles(user)
	if roles & PRIVILEGED or roles & OPERATIONAL:
		return "all", None
	if ROLE_DOCTOR in roles:
		return "doctor", frappe.db.get_value("Clinic Practitioner", {"user": user}, "name")
	if ROLE_PORTAL in roles:
		return "portal", frappe.db.get_value("Clinic Patient", {"user": user}, "name")
	return "none", None


def _esc(value: str | None) -> str:
	return frappe.db.escape(value or "")


def _doctor_patients_sql(practitioner: str) -> str:
	return f"select distinct patient from `tabClinic Appointment` where practitioner = {_esc(practitioner)}"


def has_app_permission() -> bool:
	return bool(_roles(frappe.session.user) & {*DESK_ROLES, "System Manager", ROLE_PORTAL})


# ------------------------------------------------------------------ query conditions
def appointment_query(user: str | None = None, doctype: str | None = None) -> str:
	scope, ref = _scope(user)
	if scope == "all":
		return ""
	if scope == "doctor":
		return f"`tabClinic Appointment`.practitioner = {_esc(ref)}" if ref else "1=0"
	if scope == "portal":
		return f"`tabClinic Appointment`.patient = {_esc(ref)}" if ref else "1=0"
	return "1=0"


def encounter_query(user: str | None = None, doctype: str | None = None) -> str:
	scope, ref = _scope(user)
	if scope == "all":
		return ""
	if scope == "doctor" and ref:
		return f"(`tabClinic Encounter`.practitioner = {_esc(ref)} or `tabClinic Encounter`.patient in ({_doctor_patients_sql(ref)}))"
	return "1=0"


def patient_query(user: str | None = None, doctype: str | None = None) -> str:
	scope, ref = _scope(user)
	if scope == "all":
		return ""
	if scope == "doctor" and ref:
		return f"`tabClinic Patient`.name in ({_doctor_patients_sql(ref)})"
	if scope == "portal":
		return f"`tabClinic Patient`.name = {_esc(ref)}" if ref else "1=0"
	return "1=0"


def lab_order_query(user: str | None = None, doctype: str | None = None) -> str:
	scope, ref = _scope(user)
	if scope == "all":
		return ""
	if scope == "doctor" and ref:
		return f"(`tabClinic Lab Order`.practitioner = {_esc(ref)} or `tabClinic Lab Order`.patient in ({_doctor_patients_sql(ref)}))"
	return "1=0"


def lab_result_query(user: str | None = None, doctype: str | None = None) -> str:
	scope, ref = _scope(user)
	if scope == "all":
		return ""
	if scope == "doctor" and ref:
		return f"`tabClinic Lab Result`.patient in ({_doctor_patients_sql(ref)})"
	if scope == "portal" and ref:
		return f"(`tabClinic Lab Result`.patient = {_esc(ref)} and `tabClinic Lab Result`.visible_to_patient = 1)"
	return "1=0"


def queue_token_query(user: str | None = None, doctype: str | None = None) -> str:
	scope, ref = _scope(user)
	if scope == "all":
		return ""
	if scope == "doctor" and ref:
		return f"`tabClinic Queue Token`.practitioner = {_esc(ref)}"
	return "1=0"


def feedback_query(user: str | None = None, doctype: str | None = None) -> str:
	scope, ref = _scope(user)
	if scope == "all":
		return ""
	if scope == "doctor" and ref:
		return f"`tabClinic Feedback`.practitioner = {_esc(ref)}"
	if scope == "portal" and ref:
		return f"`tabClinic Feedback`.patient = {_esc(ref)}"
	return "1=0"


# ------------------------------------------------------------------ document checks
def _doctor_has_patient(practitioner: str, patient: str | None) -> bool:
	return bool(patient) and bool(
		frappe.db.exists("Clinic Appointment", {"practitioner": practitioner, "patient": patient})
	)


def appointment_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	scope, ref = _scope(user)
	if scope == "all":
		return True
	if scope == "doctor":
		return bool(ref) and doc.practitioner == ref
	if scope == "portal":
		return bool(ref) and doc.patient == ref and ptype in ("read", "write", "print")
	return False


def encounter_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	scope, ref = _scope(user)
	if scope == "all":
		return True
	if scope == "doctor" and ref:
		if ptype == "create" or doc.is_new():
			return True
		if doc.practitioner == ref:
			return True
		return ptype in ("read", "print") and _doctor_has_patient(ref, doc.patient)
	return False


def patient_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	scope, ref = _scope(user)
	if scope == "all":
		return True
	if scope == "doctor" and ref:
		return ptype in ("read", "print") and (doc.is_new() or _doctor_has_patient(ref, doc.name))
	if scope == "portal":
		return bool(ref) and doc.name == ref and ptype in ("read", "write")
	return False


def lab_order_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	scope, ref = _scope(user)
	if scope == "all":
		return True
	if scope == "doctor" and ref:
		return doc.is_new() or doc.practitioner == ref or _doctor_has_patient(ref, doc.patient)
	return False


def lab_result_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	scope, ref = _scope(user)
	if scope == "all":
		return True
	if scope == "doctor" and ref:
		return ptype in ("read", "print") and _doctor_has_patient(ref, doc.patient)
	if scope == "portal" and ref:
		return ptype in ("read", "print") and doc.patient == ref and bool(doc.visible_to_patient)
	return False


def feedback_has_permission(doc, ptype: str = "read", user: str | None = None) -> bool:
	scope, ref = _scope(user)
	if scope == "all":
		return True
	if scope == "doctor" and ref:
		return ptype == "read" and doc.practitioner == ref
	if scope == "portal" and ref:
		return doc.is_new() or doc.patient == ref
	return False
