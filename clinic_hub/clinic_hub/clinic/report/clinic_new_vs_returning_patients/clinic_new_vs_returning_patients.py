# Copyright (c) 2026, Clinic Hub Contributors
import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.query_builder.functions import Min
from frappe.utils import add_months, getdate, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	from_date = getdate(filters.get("from_date") or add_months(nowdate(), -6))
	to_date = getdate(filters.get("to_date") or nowdate())
	a = DocType("Clinic Appointment")
	first = dict(
		frappe.qb.from_(a)
		.select(a.patient, Min(a.appointment_date))
		.where(a.status == "Completed")
		.groupby(a.patient)
		.run()
	)
	visits = (
		frappe.qb.from_(a)
		.select(a.patient, a.appointment_date)
		.where((a.status == "Completed") & (a.appointment_date.between(from_date, to_date)))
	).run(as_dict=True)
	months = {}
	seen = set()
	for v in visits:
		month = getdate(v.appointment_date).strftime("%Y-%m")
		bucket = months.setdefault(month, {"month": month, "new": 0, "returning": 0})
		if (month, v.patient) in seen:
			continue
		seen.add((month, v.patient))
		first_visit = getdate(first.get(v.patient))
		if first_visit.strftime("%Y-%m") == month:
			bucket["new"] += 1
		else:
			bucket["returning"] += 1
	rows = sorted(months.values(), key=lambda r: r["month"])
	columns = [
		{"fieldname": "month", "label": _("Month"), "fieldtype": "Data", "width": 110},
		{"fieldname": "new", "label": _("New Patients"), "fieldtype": "Int", "width": 130},
		{"fieldname": "returning", "label": _("Returning Patients"), "fieldtype": "Int", "width": 150},
	]
	chart = {
		"data": {
			"labels": [r["month"] for r in rows],
			"datasets": [
				{"name": _("New"), "values": [r["new"] for r in rows]},
				{"name": _("Returning"), "values": [r["returning"] for r in rows]},
			],
		},
		"type": "bar",
		"barOptions": {"stacked": 1},
	}
	return columns, rows, None, chart
