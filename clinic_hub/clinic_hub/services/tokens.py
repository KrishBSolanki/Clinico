"""Per-branch daily token counter and the reception queue."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from clinic_hub.services import realtime
from clinic_hub.services.rules import token_business_date
from clinic_hub.utils.common import settings

QUEUE_STATES = ("Waiting", "Called", "In Room", "Done", "Skipped")


def business_date():
	return token_business_date(now_datetime(), settings().token_reset_time)


def next_token(branch: str | None, token_date) -> int:
	"""Increment the counter row under a row lock. The first insert of the day races safely."""
	key = f"{branch or 'MAIN'}::{token_date}"
	current = frappe.db.get_value("Clinic Token Counter", key, "last_token", for_update=True)
	if current is None:
		frappe.db.savepoint("clinic_token_counter")
		try:
			frappe.get_doc(
				{
					"doctype": "Clinic Token Counter",
					"counter_key": key,
					"branch": branch,
					"token_date": token_date,
					"last_token": 0,
				}
			).insert(ignore_permissions=True)
		except frappe.DuplicateEntryError:
			frappe.db.rollback(save_point="clinic_token_counter")
		current = frappe.db.get_value("Clinic Token Counter", key, "last_token", for_update=True) or 0
	new = cint(current) + 1
	frappe.db.set_value("Clinic Token Counter", key, "last_token", new, update_modified=False)
	return new


def issue_token(appointment) -> str:
	"""Create the queue token for a checked-in appointment (idempotent)."""
	if appointment.queue_token and frappe.db.exists("Clinic Queue Token", appointment.queue_token):
		return appointment.queue_token
	day = business_date()
	number = next_token(appointment.branch, day)
	token = frappe.get_doc(
		{
			"doctype": "Clinic Queue Token",
			"appointment": appointment.name,
			"branch": appointment.branch,
			"token_date": day,
			"token_number": number,
			"room": appointment.room,
			"state": "Waiting",
		}
	).insert(ignore_permissions=True)
	appointment.db_set({"queue_token": token.name, "token_number": number}, update_modified=False)
	realtime.queue_changed(appointment.branch, day)
	return token.name


def set_token_state(token_name: str, state: str) -> None:
	if state not in QUEUE_STATES:
		frappe.throw(_("Invalid queue state {0}").format(state))
	token = frappe.get_doc("Clinic Queue Token", token_name)
	token.check_permission("write")
	token.state = state
	if state == "Called":
		token.called_at = now_datetime()
	token.save()
	realtime.queue_changed(token.branch, token.token_date)


def sync_from_appointment(appointment, state: str) -> None:
	if appointment.queue_token and frappe.db.exists("Clinic Queue Token", appointment.queue_token):
		values = {"state": state}
		if state in ("Called", "In Room"):
			values["called_at"] = now_datetime()
		frappe.db.set_value("Clinic Queue Token", appointment.queue_token, values)
		realtime.queue_changed(
			appointment.branch,
			frappe.db.get_value("Clinic Queue Token", appointment.queue_token, "token_date"),
		)


def get_queue(branch: str | None = None, token_date=None, practitioner: str | None = None) -> list[dict]:
	filters = {"token_date": token_date or business_date()}
	if branch:
		filters["branch"] = branch
	if practitioner:
		filters["practitioner"] = practitioner
	return frappe.get_list(
		"Clinic Queue Token",
		filters=filters,
		fields=[
			"name",
			"appointment",
			"patient",
			"patient_name",
			"practitioner",
			"token_number",
			"state",
			"called_at",
			"room",
			"branch",
			"priority",
		],
		order_by="priority desc, token_number asc",
		limit_page_length=500,
	)
