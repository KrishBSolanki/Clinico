# Copyright (c) 2026, Clinic Hub Contributors
import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.query_builder.functions import DateDiff
from frappe.utils import nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	si = DocType("Sales Invoice")
	q = (
		frappe.qb.from_(si)
		.select(
			si.name,
			si.clinic_patient,
			si.customer_name,
			si.posting_date,
			si.due_date,
			si.grand_total,
			si.outstanding_amount,
			DateDiff(nowdate(), si.posting_date).as_("age_days"),
		)
		.where((si.docstatus == 1) & (si.clinic_patient.isnotnull()) & (si.outstanding_amount > 0))
		.orderby(si.posting_date)
	)
	if filters.get("company"):
		q = q.where(si.company == filters.company)
	rows = q.run(as_dict=True)
	columns = [
		{
			"fieldname": "name",
			"label": _("Invoice"),
			"fieldtype": "Link",
			"options": "Sales Invoice",
			"width": 160,
		},
		{
			"fieldname": "clinic_patient",
			"label": _("Patient"),
			"fieldtype": "Link",
			"options": "Clinic Patient",
			"width": 150,
		},
		{"fieldname": "customer_name", "label": _("Name"), "fieldtype": "Data", "width": 180},
		{"fieldname": "posting_date", "label": _("Date"), "fieldtype": "Date", "width": 100},
		{"fieldname": "grand_total", "label": _("Total"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "outstanding_amount", "label": _("Outstanding"), "fieldtype": "Currency", "width": 120},
		{"fieldname": "age_days", "label": _("Age (days)"), "fieldtype": "Int", "width": 100},
	]
	return columns, rows
