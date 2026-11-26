# Copyright (c) 2026, Clinic Hub Contributors
import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.query_builder.functions import Count, Sum
from frappe.utils import add_days, nowdate

GROUPS = {"Practitioner": "practitioner", "Service": "service", "Department": "department"}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	group = GROUPS.get(filters.get("group_by") or "Practitioner", "practitioner")
	si = DocType("Sales Invoice")
	sii = DocType("Sales Invoice Item")
	a = DocType("Clinic Appointment")
	svc = DocType("Clinic Service")
	key = {"practitioner": a.practitioner_name, "service": svc.service_name, "department": a.department}[
		group
	]
	q = (
		frappe.qb.from_(sii)
		.join(si)
		.on(si.name == sii.parent)
		.left_join(a)
		.on(a.name == si.clinic_appointment)
		.left_join(svc)
		.on(svc.item == sii.item_code)
		.select(key.as_("group_value"), Count(sii.name).as_("lines"), Sum(sii.net_amount).as_("net_amount"))
		.where(
			(si.docstatus == 1)
			& (si.clinic_patient.isnotnull())
			& (
				si.posting_date.between(
					filters.get("from_date") or add_days(nowdate(), -30), filters.get("to_date") or nowdate()
				)
			)
		)
		.groupby(key)
		.orderby(Sum(sii.net_amount), order=frappe.qb.desc)
	)
	if filters.get("company"):
		q = q.where(si.company == filters.company)
	rows = q.run(as_dict=True)
	for r in rows:
		r["group_value"] = r.group_value or _("Other")
	columns = [
		{
			"fieldname": "group_value",
			"label": _(filters.get("group_by") or "Practitioner"),
			"fieldtype": "Data",
			"width": 220,
		},
		{"fieldname": "lines", "label": _("Invoice Lines"), "fieldtype": "Int", "width": 120},
		{"fieldname": "net_amount", "label": _("Net Revenue"), "fieldtype": "Currency", "width": 160},
	]
	chart = {
		"data": {
			"labels": [r.group_value for r in rows[:15]],
			"datasets": [{"name": _("Revenue"), "values": [r.net_amount for r in rows[:15]]}],
		},
		"type": "bar",
	}
	return columns, rows, None, chart
