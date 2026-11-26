"""Backfill slot_key for active appointments and clear it for inactive ones. Safe to run twice."""

import frappe

from clinic_hub.constants import INACTIVE_STATUSES
from clinic_hub.services.slot_engine import make_slot_key


def execute():
	if not frappe.db.table_exists("Clinic Appointment"):
		return
	frappe.db.sql(
		"update `tabClinic Appointment` set slot_key = null where status in %(s)s or mode = 'Walk-in'",
		{"s": INACTIVE_STATUSES},
	)
	rows = frappe.get_all(
		"Clinic Appointment",
		filters={
			"status": ("not in", INACTIVE_STATUSES),
			"mode": ("!=", "Walk-in"),
			"slot_key": ("is", "not set"),
		},
		fields=["name", "practitioner", "appointment_date", "start_time", "overbook_index"],
	)
	used = set(frappe.get_all("Clinic Appointment", filters={"slot_key": ("is", "set")}, pluck="slot_key"))
	for r in rows:
		index = r.overbook_index or 0
		key = make_slot_key(r.practitioner, r.appointment_date, r.start_time, index)
		while key in used:
			index += 1
			key = make_slot_key(r.practitioner, r.appointment_date, r.start_time, index)
		used.add(key)
		frappe.db.set_value(
			"Clinic Appointment", r.name, {"slot_key": key, "overbook_index": index}, update_modified=False
		)
