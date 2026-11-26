# Copyright (c) 2026, Clinic Hub Contributors
import frappe
from frappe import _
from frappe.query_builder import Case, DocType
from frappe.query_builder.functions import Count, Sum
from frappe.utils import add_days, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	a = DocType("Clinic Appointment")

	def count_status(status):
		return Sum(Case().when(a.status == status, 1).else_(0))

	q = (
		frappe.qb.from_(a)
		.select(
			a.practitioner,
			a.practitioner_name,
			Count(a.name).as_("total"),
			count_status("Completed").as_("completed"),
			count_status("Cancelled").as_("cancelled"),
			count_status("No Show").as_("no_show"),
		)
		.where(
			a.appointment_date.between(
				filters.get("from_date") or add_days(nowdate(), -30), filters.get("to_date") or nowdate()
			)
		)
		.groupby(a.practitioner, a.practitioner_name)
	)
	if filters.get("branch"):
		q = q.where(a.branch == filters.branch)
	rows = q.run(as_dict=True)
	for r in rows:
		r["no_show_rate"] = round(100.0 * (r.no_show or 0) / r.total, 1) if r.total else 0
		r["cancellation_rate"] = round(100.0 * (r.cancelled or 0) / r.total, 1) if r.total else 0
	columns = [
		{
			"fieldname": "practitioner",
			"label": _("Practitioner"),
			"fieldtype": "Link",
			"options": "Clinic Practitioner",
			"width": 140,
		},
		{"fieldname": "practitioner_name", "label": _("Name"), "fieldtype": "Data", "width": 180},
		{"fieldname": "total", "label": _("Total"), "fieldtype": "Int", "width": 90},
		{"fieldname": "completed", "label": _("Completed"), "fieldtype": "Int", "width": 100},
		{"fieldname": "cancelled", "label": _("Cancelled"), "fieldtype": "Int", "width": 100},
		{"fieldname": "no_show", "label": _("No Show"), "fieldtype": "Int", "width": 90},
		{"fieldname": "no_show_rate", "label": _("No-show %"), "fieldtype": "Percent", "width": 110},
		{
			"fieldname": "cancellation_rate",
			"label": _("Cancellation %"),
			"fieldtype": "Percent",
			"width": 120,
		},
	]
	return columns, rows
