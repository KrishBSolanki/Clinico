# Copyright (c) 2026, Clinic Hub Contributors
import frappe
from frappe import _
from frappe.utils import cint

from clinic_hub.services.pharmacy import near_expiry


def execute(filters=None):
	filters = frappe._dict(filters or {})
	rows = near_expiry(cint(filters.get("days")) or 30)
	columns = [
		{"fieldname": "item", "label": _("Item"), "fieldtype": "Link", "options": "Item", "width": 200},
		{"fieldname": "name", "label": _("Batch"), "fieldtype": "Link", "options": "Batch", "width": 160},
		{"fieldname": "expiry_date", "label": _("Expiry"), "fieldtype": "Date", "width": 110},
		{"fieldname": "batch_qty", "label": _("Quantity"), "fieldtype": "Float", "width": 110},
	]
	return columns, rows
