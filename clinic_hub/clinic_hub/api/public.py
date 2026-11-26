"""Public booking page and authenticated patient portal.

Same booking rules as reception (the appointment controller enforces them).
Rate-limited per IP, and responses never reveal whether a patient record exists.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, getdate, nowdate, validate_email_address

from clinic_hub.api import clean_date, clean_link, clean_time, date_range
from clinic_hub.constants import ROLE_PORTAL
from clinic_hub.exceptions import FeatureDisabledError
from clinic_hub.services import appointments as appt_svc
from clinic_hub.services import booking
from clinic_hub.utils.masking import dedupe_key, normalize_mobile


def _require_public() -> None:
	if not frappe.db.get_single_value("Clinic Settings", "enable_public_booking"):
		frappe.throw(_("Online booking is not available"), FeatureDisabledError)


def _require_portal() -> str:
	if not frappe.db.get_single_value("Clinic Settings", "enable_portal"):
		frappe.throw(_("The patient portal is not enabled"), FeatureDisabledError)
	if ROLE_PORTAL not in frappe.get_roles():
		raise frappe.PermissionError
	patient = frappe.db.get_value("Clinic Patient", {"user": frappe.session.user, "status": "Active"}, "name")
	if not patient:
		raise frappe.PermissionError(_("No patient record is linked to your account"))
	return patient


@frappe.whitelist(methods=["GET"], allow_guest=True)
@rate_limit(limit=120, seconds=60)
def catalog() -> dict:
	if frappe.session.user == "Guest":
		_require_public()
	return {
		"practitioners": frappe.get_all(
			"Clinic Practitioner",
			filters={"active": 1},
			fields=["name", "practitioner_name", "department", "qualification"],
			order_by="practitioner_name asc",
			limit=500,
		),
		"services": frappe.get_all(
			"Clinic Service",
			filters={"is_active": 1, "service_type": ("in", ["Consultation", "Procedure"])},
			fields=["name", "service_type", "department", "duration_minutes", "default_price"],
			limit=500,
		),
		"departments": frappe.get_all("Clinic Department", filters={"is_active": 1}, pluck="name"),
	}


@frappe.whitelist(methods=["GET"], allow_guest=True)
@rate_limit(limit=60, seconds=60)
def slots(practitioner: str, from_date: str, to_date: str | None = None) -> list[dict]:
	if frappe.session.user == "Guest":
		_require_public()
	practitioner = clean_link("Clinic Practitioner", practitioner)
	if not frappe.db.get_value("Clinic Practitioner", practitioner, "active"):
		return []
	f, t = date_range(from_date, to_date, max_days=14)
	if getdate(t) > getdate(add_days(nowdate(), 90)):
		frappe.throw(_("Bookings open up to 90 days ahead"))
	# Public view exposes availability only, never who booked.
	return [
		{"date": s.date, "start": s.start, "end": s.end}
		for s in booking.get_slots(practitioner, f, t)
		if s.available
	]


@frappe.whitelist(methods=["POST"], allow_guest=True)
@rate_limit(limit=10, seconds=3600)
def book(
	practitioner: str,
	appointment_date: str,
	start_time: str,
	first_name: str,
	mobile: str,
	dob: str | None = None,
	last_name: str | None = None,
	email: str | None = None,
	service: str | None = None,
	reason: str | None = None,
	consent: int = 0,
	consent_sms: int = 0,
	consent_email: int = 0,
	consent_whatsapp: int = 0,
) -> dict:
	_require_public()
	if not cint(consent):
		frappe.throw(_("Please accept the data processing consent to book"))
	first_name = (first_name or "").strip()[:80]
	if not first_name:
		frappe.throw(_("Enter your name"))
	digits = normalize_mobile(mobile)
	if len(digits) < 10:
		frappe.throw(_("Enter a valid mobile number"))
	if email:
		email = validate_email_address(email.strip(), throw=True)
	dob = clean_date(dob, "dob") if dob else None

	patient = _find_or_create_patient(
		first_name,
		(last_name or "").strip()[:80] or None,
		digits,
		dob,
		email,
		consent_sms,
		consent_email,
		consent_whatsapp,
	)
	doc = appt_svc.book(
		{
			"patient": patient,
			"practitioner": clean_link("Clinic Practitioner", practitioner),
			"service": clean_link("Clinic Service", service, required=False),
			"appointment_date": clean_date(appointment_date, "appointment_date"),
			"start_time": clean_time(start_time, "start_time"),
			"reason": (reason or "")[:500] or None,
			"source": "Public",
		},
		ignore_permissions=True,
	)
	return {
		"reference": doc.name,
		"date": str(doc.appointment_date),
		"time": str(doc.start_time)[:5],
		"practitioner": doc.practitioner_name,
	}


def _find_or_create_patient(
	first_name, last_name, mobile, dob, email, consent_sms, consent_email, consent_whatsapp
) -> str:
	"""Silent match on the dedupe key. Never tells the caller whether a match existed."""
	rule = frappe.db.get_single_value("Clinic Settings", "patient_dedupe_rule") or "Mobile + Date of Birth"
	key = dedupe_key(rule if rule != "None" else "Mobile + Date of Birth", mobile, dob)
	existing = (
		frappe.db.get_value("Clinic Patient", {"dedupe_key": key, "status": "Active"}, "name")
		if key
		else None
	)
	if existing:
		return existing
	doc = frappe.get_doc(
		{
			"doctype": "Clinic Patient",
			"first_name": first_name,
			"last_name": last_name,
			"mobile": mobile,
			"dob": dob,
			"email": email,
			"consent_data_use": 1,
			"consent_sms": cint(consent_sms),
			"consent_email": cint(consent_email),
			"consent_whatsapp": cint(consent_whatsapp),
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


# ------------------------------------------------------------------ portal (logged-in patients)
@frappe.whitelist(methods=["GET"])
def my_appointments() -> list[dict]:
	patient = _require_portal()
	return frappe.get_all(
		"Clinic Appointment",
		filters={"patient": patient},
		fields=[
			"name",
			"practitioner_name",
			"service",
			"appointment_date",
			"start_time",
			"status",
			"mode",
			"video_link",
			"invoice_status",
			"outstanding_amount",
		],
		order_by="appointment_date desc",
		limit=200,
	)


@frappe.whitelist(methods=["POST"])
def portal_book(
	practitioner: str,
	appointment_date: str,
	start_time: str,
	service: str | None = None,
	reason: str | None = None,
) -> dict:
	patient = _require_portal()
	doc = appt_svc.book(
		{
			"patient": patient,
			"practitioner": clean_link("Clinic Practitioner", practitioner),
			"service": clean_link("Clinic Service", service, required=False),
			"appointment_date": clean_date(appointment_date, "appointment_date"),
			"start_time": clean_time(start_time, "start_time"),
			"reason": (reason or "")[:500] or None,
			"source": "Portal",
		},
		ignore_permissions=True,
	)
	return {"reference": doc.name}


@frappe.whitelist(methods=["POST"])
def portal_cancel(name: str, reason: str | None = None) -> dict:
	patient = _require_portal()
	name = clean_link("Clinic Appointment", name)
	if frappe.db.get_value("Clinic Appointment", name, "patient") != patient:
		raise frappe.PermissionError
	appt_svc.transition(
		name, "Cancel", reason=(reason or "Cancelled by patient")[:500], ignore_permissions=True
	)
	return {"ok": True}


@frappe.whitelist(methods=["GET"])
def my_results() -> list[dict]:
	patient = _require_portal()
	return frappe.get_all(
		"Clinic Lab Result",
		filters={"patient": patient, "visible_to_patient": 1, "status": "Verified"},
		fields=["name", "test_template", "verified_on"],
		order_by="verified_on desc",
		limit=200,
	)


@frappe.whitelist(methods=["POST"])
def submit_feedback(appointment: str, rating: float, comment: str | None = None) -> dict:
	patient = _require_portal()
	appointment = clean_link("Clinic Appointment", appointment)
	if frappe.db.get_value("Clinic Appointment", appointment, "patient") != patient:
		raise frappe.PermissionError
	rating = max(0.0, min(float(rating), 1.0))
	name = frappe.db.get_value("Clinic Feedback", {"appointment": appointment}, "name")
	doc = frappe.get_doc("Clinic Feedback", name) if name else frappe.new_doc("Clinic Feedback")
	doc.appointment = appointment
	doc.rating = rating
	doc.comment = (comment or "")[:2000] or None
	doc.save()
	return {"ok": True}
