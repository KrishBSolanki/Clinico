from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, nowdate

from clinic_hub.api import (
	clean_choice,
	clean_date,
	clean_limit,
	clean_link,
	clean_time,
	date_range,
	require_roles,
)
from clinic_hub.constants import APPOINTMENT_STATUSES, ROLE_DOCTOR, ROLE_NURSE, ROLE_RECEPTIONIST
from clinic_hub.services import appointments as svc
from clinic_hub.services import booking, tokens
from clinic_hub.services import status_rules as sr
from clinic_hub.utils.common import as_plain

LIST_FIELDS = [
	"name",
	"patient",
	"patient_name",
	"practitioner",
	"practitioner_name",
	"service",
	"room",
	"branch",
	"appointment_date",
	"start_time",
	"end_time",
	"duration",
	"status",
	"mode",
	"token_number",
	"sales_invoice",
	"invoice_status",
	"outstanding_amount",
	"is_follow_up",
	"fee_amount",
	"modified",
]
MODES = ("In Clinic", "Walk-in", "Video")


@frappe.whitelist(methods=["GET"])
def get_slots(practitioner: str, from_date: str, to_date: str | None = None) -> list[dict]:
	if not frappe.has_permission("Clinic Appointment", "read"):
		raise frappe.PermissionError
	practitioner = clean_link("Clinic Practitioner", practitioner, "practitioner")
	f, t = date_range(from_date, to_date, max_days=31)
	return [s.to_dict() for s in booking.get_slots(practitioner, f, t)]


@frappe.whitelist(methods=["GET"])
def list_appointments(
	from_date: str,
	to_date: str | None = None,
	practitioner: str | None = None,
	status: str | None = None,
	branch: str | None = None,
	room: str | None = None,
	patient: str | None = None,
	limit: int | None = None,
) -> list[dict]:
	f, t = date_range(from_date, to_date)
	filters: dict = {"appointment_date": ["between", [f, t]]}
	if practitioner:
		filters["practitioner"] = clean_link("Clinic Practitioner", practitioner)
	if status:
		filters["status"] = clean_choice(status, APPOINTMENT_STATUSES, "status")
	if branch:
		filters["branch"] = clean_link("Branch", branch)
	if room:
		filters["room"] = clean_link("Clinic Room", room)
	if patient:
		filters["patient"] = clean_link("Clinic Patient", patient)
	return frappe.get_list(
		"Clinic Appointment",
		filters=filters,
		fields=LIST_FIELDS,
		order_by="appointment_date asc, start_time asc",
		limit_page_length=clean_limit(limit, 500, 2000),
	)


@frappe.whitelist(methods=["GET"])
def get_appointment(name: str) -> dict:
	doc = frappe.get_doc("Clinic Appointment", clean_link("Clinic Appointment", name))
	doc.check_permission("read")
	data = as_plain(doc)
	data["allowed_actions"] = sr.allowed_actions(doc.status, frappe.get_roles())
	return data


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_RECEPTIONIST, ROLE_DOCTOR, ROLE_NURSE)
def book(
	patient: str,
	practitioner: str,
	appointment_date: str | None = None,
	start_time: str | None = None,
	service: str | None = None,
	room: str | None = None,
	mode: str | None = None,
	reason: str | None = None,
	source: str | None = None,
	package_usage: str | None = None,
	follow_up_of: str | None = None,
) -> dict:
	mode = clean_choice(mode, MODES, "mode", "In Clinic")
	data = {
		"patient": clean_link("Clinic Patient", patient, "patient"),
		"practitioner": clean_link("Clinic Practitioner", practitioner, "practitioner"),
		"service": clean_link("Clinic Service", service, "service", required=False),
		"room": clean_link("Clinic Room", room, "room", required=False),
		"mode": mode,
		"reason": (reason or "")[:1000] or None,
		"source": clean_choice(source, ("Reception", "Phone", "Portal", "API"), "source", "Reception"),
		"package_usage": clean_link("Clinic Package Usage", package_usage, required=False),
		"follow_up_of": clean_link("Clinic Appointment", follow_up_of, required=False),
	}
	if mode != "Walk-in":
		data["appointment_date"] = clean_date(appointment_date, "appointment_date")
		data["start_time"] = clean_time(start_time, "start_time")
	doc = svc.book(data)
	return get_appointment(doc.name)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_RECEPTIONIST, ROLE_NURSE)
def walk_in(patient: str, practitioner: str, service: str | None = None, reason: str | None = None) -> dict:
	return book(
		patient=patient,
		practitioner=practitioner,
		service=service,
		reason=reason,
		mode="Walk-in",
		source="Reception",
	)


@frappe.whitelist(methods=["POST"])
def transition(name: str, action: str, modified: str | None = None, reason: str | None = None) -> dict:
	clean_choice(action, tuple(sr.TRANSITIONS), "action")
	doc = svc.transition(
		clean_link("Clinic Appointment", name),
		action,
		client_modified=modified,
		reason=(reason or "")[:1000] or None,
	)
	return get_appointment(doc.name)


@frappe.whitelist(methods=["POST"])
def cancel(name: str, reason: str | None = None, modified: str | None = None) -> dict:
	return transition(name, "Cancel", modified=modified, reason=reason)


@frappe.whitelist(methods=["POST"])
def reschedule(
	name: str,
	appointment_date: str,
	start_time: str,
	modified: str | None = None,
	reason: str | None = None,
	practitioner: str | None = None,
) -> dict:
	doc = svc.reschedule(
		clean_link("Clinic Appointment", name),
		clean_date(appointment_date, "appointment_date"),
		clean_time(start_time, "start_time"),
		client_modified=modified,
		reason=(reason or "")[:1000] or None,
		practitioner=clean_link("Clinic Practitioner", practitioner, required=False),
	)
	return get_appointment(doc.name)


@frappe.whitelist(methods=["GET"])
def calendar(
	from_date: str,
	to_date: str | None = None,
	practitioner: str | None = None,
	room: str | None = None,
	branch: str | None = None,
) -> dict:
	"""Day/week view payload: appointments plus each practitioner's working slots."""
	f, t = date_range(from_date, to_date or add_days(from_date, 6), max_days=31)
	rows = list_appointments(f, t, practitioner=practitioner, room=room, branch=branch)
	prac_filters = {"active": 1}
	if practitioner:
		prac_filters["name"] = practitioner
	if branch:
		prac_filters["default_branch"] = branch
	practitioners = frappe.get_list(
		"Clinic Practitioner",
		filters=prac_filters,
		fields=["name", "practitioner_name", "department", "calendar_color"],
		limit_page_length=100,
	)
	return {"appointments": rows, "practitioners": practitioners}


# ------------------------------------------------------------------ queue
@frappe.whitelist(methods=["GET"])
def get_queue(branch: str | None = None, practitioner: str | None = None) -> list[dict]:
	if not frappe.has_permission("Clinic Queue Token", "read"):
		raise frappe.PermissionError
	return tokens.get_queue(
		clean_link("Branch", branch, required=False),
		practitioner=clean_link("Clinic Practitioner", practitioner, required=False),
	)


@frappe.whitelist(methods=["POST"])
def set_queue_state(token: str, state: str) -> dict:
	tokens.set_token_state(
		clean_link("Clinic Queue Token", token), clean_choice(state, tokens.QUEUE_STATES, "state")
	)
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def call_next(practitioner: str, branch: str | None = None) -> dict | None:
	practitioner = clean_link("Clinic Practitioner", practitioner)
	waiting = [q for q in tokens.get_queue(branch, practitioner=practitioner) if q.state == "Waiting"]
	if not waiting:
		return None
	tokens.set_token_state(waiting[0].name, "Called")
	return waiting[0]


@frappe.whitelist(methods=["GET"])
def today(branch: str | None = None) -> list[dict]:
	return list_appointments(nowdate(), nowdate(), branch=branch)
