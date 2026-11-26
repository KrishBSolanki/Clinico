# Copyright (c) 2026, Clinic Hub Contributors
import frappe
from frappe import _
from frappe.utils import add_days, date_diff, nowdate

from clinic_hub.services.dashboard import utilisation


def execute(filters=None):
	filters = frappe._dict(filters or {})
	from_date = filters.get("from_date") or add_days(nowdate(), -6)
	to_date = filters.get("to_date") or nowdate()
	if date_diff(to_date, from_date) > 31:
		frappe.throw(_("Choose a range of 31 days or less"))
	rows = utilisation(from_date, to_date, filters.get("branch"), limit=200)
	columns = [
		{
			"fieldname": "practitioner",
			"label": _("Practitioner"),
			"fieldtype": "Link",
			"options": "Clinic Practitioner",
			"width": 140,
		},
		{"fieldname": "practitioner_name", "label": _("Name"), "fieldtype": "Data", "width": 180},
		{"fieldname": "slots", "label": _("Capacity"), "fieldtype": "Int", "width": 100},
		{"fieldname": "booked", "label": _("Booked"), "fieldtype": "Int", "width": 100},
		{"fieldname": "utilisation", "label": _("Utilisation %"), "fieldtype": "Percent", "width": 120},
	]
	return columns, rows
