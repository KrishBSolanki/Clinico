# Copyright (c) 2026, Clinic Hub Contributors
import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.query_builder.functions import Count
from frappe.utils import add_days, cint, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	e = DocType("Clinic Encounter")
	d = DocType("Clinic Encounter Diagnosis")
	q = (
		frappe.qb.from_(d)
		.join(e)
		.on((e.name == d.parent) & (d.parenttype == "Clinic Encounter"))
		.select(d.diagnosis, d.icd_code, Count(d.name).as_("count"))
		.where(
			e.encounter_date.between(
				filters.get("from_date") or add_days(nowdate(), -90), filters.get("to_date") or nowdate()
			)
		)
		.groupby(d.diagnosis, d.icd_code)
		.orderby(Count(d.name), order=frappe.qb.desc)
		.limit(cint(filters.get("limit")) or 25)
	)
	if filters.get("practitioner"):
		q = q.where(e.practitioner == filters.practitioner)
	rows = q.run(as_dict=True)
	columns = [
		{"fieldname": "diagnosis", "label": _("Diagnosis"), "fieldtype": "Data", "width": 260},
		{"fieldname": "icd_code", "label": _("ICD Code"), "fieldtype": "Data", "width": 110},
		{"fieldname": "count", "label": _("Encounters"), "fieldtype": "Int", "width": 110},
	]
	return columns, rows
