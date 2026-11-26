"""Sync rule 8: confirmed appointments are mirrored as Frappe Events for the practitioner."""

from __future__ import annotations

import datetime as dt

import frappe

from clinic_hub.services import slot_engine as se

CALENDAR_STATUSES = ("Confirmed", "Checked In", "In Consultation")


def _bounds(appt) -> tuple[dt.datetime, dt.datetime]:
	start = dt.datetime.combine(frappe.utils.getdate(appt.appointment_date), dt.time(0)) + dt.timedelta(
		minutes=se.to_minutes(appt.start_time)
	)
	minutes = se.to_minutes(appt.end_time) - se.to_minutes(appt.start_time) if appt.end_time else 15
	return start, start + dt.timedelta(minutes=max(minutes, 5))


def upsert_event(appt) -> str | None:
	if appt.status not in CALENDAR_STATUSES:
		remove_event(appt)
		return None
	starts_on, ends_on = _bounds(appt)
	practitioner = (
		frappe.db.get_value(
			"Clinic Practitioner", appt.practitioner, ["user", "calendar_color"], as_dict=True
		)
		or {}
	)
	values = {
		# Subject avoids patient names: calendars are shared and synced to devices.
		"subject": f"Appointment {appt.name}",
		"starts_on": starts_on,
		"ends_on": ends_on,
		"color": practitioner.get("calendar_color"),
		"description": appt.service or "",
	}
	if appt.event and frappe.db.exists("Event", appt.event):
		frappe.db.set_value("Event", appt.event, values)
		return appt.event
	event = frappe.get_doc(
		{
			"doctype": "Event",
			"event_type": "Private",
			"send_reminder": 0,
			"reference_doctype": "Clinic Appointment",
			"reference_docname": appt.name,
			**values,
		}
	)
	event.insert(ignore_permissions=True)
	if practitioner.get("user"):
		share = getattr(frappe.share, "add_docshare", None) or frappe.share.add
		share(
			"Event",
			event.name,
			practitioner["user"],
			read=1,
			write=0,
			notify=0,
			flags={"ignore_share_permission": True},
		)
	appt.db_set("event", event.name, update_modified=False)
	return event.name


def remove_event(appt) -> None:
	if appt.event and frappe.db.exists("Event", appt.event):
		frappe.flags.clinic_event_cleanup = True
		try:
			frappe.delete_doc("Event", appt.event, ignore_permissions=True, force=True)
		finally:
			frappe.flags.clinic_event_cleanup = False
	if appt.event:
		appt.db_set("event", None, update_modified=False)
