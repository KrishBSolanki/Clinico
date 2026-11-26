# Copyright (c) 2026, Clinic Hub Contributors
import frappe
from frappe import _
from frappe.utils import nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	date = filters.get("date") or nowdate()
	conditions = {"appointment_date": date}
	for key in ("practitioner", "branch", "status"):
		if filters.get(key):
			conditions[key] = filters.get(key)
	rows = frappe.get_list(
		"Clinic Appointment",
		filters=conditions,
		fields=[
			"start_time",
			"name",
			"patient_name",
			"practitioner_name",
			"service",
			"room",
			"status",
			"token_number",
			"invoice_status",
			"outstanding_amount",
		],
		order_by="start_time asc",
		limit_page_length=0,
	)
	columns = [
		{"fieldname": "start_time", "label": _("Time"), "fieldtype": "Time", "width": 80},
		{
			"fieldname": "name",
			"label": _("Appointment"),
			"fieldtype": "Link",
			"options": "Clinic Appointment",
			"width": 150,
		},
		{"fieldname": "patient_name", "label": _("Patient"), "fieldtype": "Data", "width": 180},
		{"fieldname": "practitioner_name", "label": _("Practitioner"), "fieldtype": "Data", "width": 160},
		{
			"fieldname": "service",
			"label": _("Service"),
			"fieldtype": "Link",
			"options": "Clinic Service",
			"width": 140,
		},
		{
			"fieldname": "room",
			"label": _("Room"),
			"fieldtype": "Link",
			"options": "Clinic Room",
			"width": 100,
		},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 120},
		{"fieldname": "token_number", "label": _("Token"), "fieldtype": "Int", "width": 70},
		{"fieldname": "invoice_status", "label": _("Invoice"), "fieldtype": "Data", "width": 110},
		{"fieldname": "outstanding_amount", "label": _("Outstanding"), "fieldtype": "Currency", "width": 110},
	]
	counts = {}
	for r in rows:
		counts[r.status] = counts.get(r.status, 0) + 1
	chart = {
		"data": {
			"labels": list(counts),
			"datasets": [{"name": _("Appointments"), "values": list(counts.values())}],
		},
		"type": "bar",
	}
	return columns, rows, None, chart
