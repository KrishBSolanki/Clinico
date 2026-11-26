"""Patient messages (email, SMS, WhatsApp-ready). Consent flags are honoured and every
send goes through frappe.enqueue. Delivery is idempotent per (template, document)."""

from __future__ import annotations

import datetime as dt

import frappe
from frappe.query_builder import DocType
from frappe.utils import add_days, get_url, getdate, now_datetime, nowdate

from clinic_hub.services import rules
from clinic_hub.services import slot_engine as se
from clinic_hub.utils.common import log_error, settings

TEMPLATES = {
	"booking": "Clinic Booking",
	"confirmation": "Clinic Confirmation",
	"reminder": "Clinic Reminder",
	"reschedule": "Clinic Reschedule",
	"cancellation": "Clinic Cancellation",
	"invoice": "Clinic Invoice",
	"prescription_ready": "Clinic Prescription Ready",
	"follow_up_due": "Clinic Follow-up Due",
	"lab_result_ready": "Clinic Lab Result Ready",
}
CHANNEL_CONSENT = {"Email": "consent_email", "SMS": "consent_sms", "WhatsApp": "consent_whatsapp"}


def notify(key: str, doc, *, dedupe_key: str | None = None) -> None:
	"""Queue a message for the patient on `doc` (appointment, encounter, invoice, lab result)."""
	if frappe.flags.in_import or frappe.flags.in_install or getattr(frappe.flags, "clinic_mute", False):
		return
	frappe.enqueue(
		"clinic_hub.services.notifications.deliver",
		queue="short",
		enqueue_after_commit=True,
		key=key,
		reference_doctype=doc.doctype,
		reference_name=doc.name,
		dedupe_key=dedupe_key or key,
	)


def _already_sent(reference_doctype: str, reference_name: str, dedupe_key: str, channel: str) -> bool:
	return bool(
		frappe.db.exists(
			"Clinic Message Log",
			{
				"reference_doctype": reference_doctype,
				"reference_name": reference_name,
				"template_key": dedupe_key,
				"channel": channel,
				"status": "Sent",
			},
		)
	)


def _log(channel, dedupe_key, patient, reference_doctype, reference_name, status, detail="") -> None:
	frappe.get_doc(
		{
			"doctype": "Clinic Message Log",
			"channel": channel,
			"template_key": dedupe_key,
			"patient": patient,
			"reference_doctype": reference_doctype,
			"reference_name": reference_name,
			"status": status,
			"detail": detail[:500],
		}
	).insert(ignore_permissions=True)


def deliver(key: str, reference_doctype: str, reference_name: str, dedupe_key: str | None = None) -> None:
	dedupe_key = dedupe_key or key
	if not frappe.db.exists(reference_doctype, reference_name):
		return
	doc = frappe.get_doc(reference_doctype, reference_name)
	patient_name = doc.get("patient") or doc.get("clinic_patient")
	if not patient_name:
		return
	patient = frappe.get_doc("Clinic Patient", patient_name)
	template_name = TEMPLATES.get(key)
	template = (
		frappe.get_doc("Email Template", template_name)
		if template_name and frappe.db.exists("Email Template", template_name)
		else None
	)
	if not template:
		return
	context = {
		"doc": doc,
		"patient": patient,
		"clinic_name": _clinic_name(),
		"portal_url": get_url("/clinic/portal"),
	}
	subject = frappe.render_template(template.subject or "", context)
	body = frappe.render_template(
		template.response_html if template.use_html else template.response or "", context
	)
	text = frappe.utils.strip_html_tags(body)

	for channel, consent_field in CHANNEL_CONSENT.items():
		if _already_sent(reference_doctype, reference_name, dedupe_key, channel):
			continue
		if not patient.get(consent_field):
			continue
		try:
			if channel == "Email" and patient.email:
				frappe.sendmail(
					recipients=[patient.email],
					subject=subject,
					message=body,
					reference_doctype=reference_doctype,
					reference_name=reference_name,
				)
			elif channel == "SMS" and patient.mobile:
				from frappe.core.doctype.sms_settings.sms_settings import send_sms

				if not frappe.db.get_single_value("SMS Settings", "sms_gateway_url"):
					_log(
						channel,
						dedupe_key,
						patient.name,
						reference_doctype,
						reference_name,
						"Skipped",
						"SMS gateway not configured",
					)
					continue
				send_sms([patient.mobile], text, success_msg=False)
			elif channel == "WhatsApp" and patient.mobile:
				senders = frappe.get_hooks("clinic_whatsapp_sender")
				if not senders:
					_log(
						channel,
						dedupe_key,
						patient.name,
						reference_doctype,
						reference_name,
						"Skipped",
						"No WhatsApp sender hook",
					)
					continue
				frappe.get_attr(senders[-1])(
					mobile=patient.mobile,
					message=text,
					template_key=key,
					reference_doctype=reference_doctype,
					reference_name=reference_name,
				)
			else:
				continue
			_log(channel, dedupe_key, patient.name, reference_doctype, reference_name, "Sent")
		except Exception as exc:
			_log(
				channel,
				dedupe_key,
				patient.name,
				reference_doctype,
				reference_name,
				"Failed",
				type(exc).__name__,
			)
			log_error("message delivery failed", reference=reference_name, channel=channel)


def _clinic_name() -> str:
	from clinic_hub.services.ui_config import active_branding

	return active_branding().get("clinic_name") or "Clinic"


def send_due_reminders() -> None:
	lead_hours = rules.parse_lead_hours(settings().reminder_lead_hours)
	if not lead_hours:
		return
	now = now_datetime()
	appt = DocType("Clinic Appointment")
	rows = (
		frappe.qb.from_(appt)
		.select(appt.name, appt.appointment_date, appt.start_time)
		.where(
			(appt.status.isin(["Scheduled", "Confirmed"]))
			& (appt.appointment_date.between(now.date(), add_days(now.date(), max(lead_hours) // 24 + 1)))
		)
	).run(as_dict=True)
	for r in rows:
		start = dt.datetime.combine(getdate(r.appointment_date), dt.time(0)) + dt.timedelta(
			minutes=se.to_minutes(r.start_time)
		)
		for h in lead_hours:
			if rules.reminder_due(start, now, h):
				doc = frappe.get_doc("Clinic Appointment", r.name)
				notify("reminder", doc, dedupe_key=f"reminder_{h}h")


def send_follow_up_due() -> None:
	for name in frappe.get_all(
		"Clinic Encounter", filters={"follow_up_date": add_days(nowdate(), 1)}, pluck="name"
	):
		notify("follow_up_due", frappe.get_doc("Clinic Encounter", name))
