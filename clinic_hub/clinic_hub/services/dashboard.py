"""Dashboard aggregates. Database aggregation only (frappe.qb), never loops over documents."""

from __future__ import annotations

import frappe
from frappe.query_builder import DocType
from frappe.query_builder.functions import Count, IfNull, Min, Sum
from frappe.utils import flt, getdate, nowdate

from clinic_hub.services import booking


def _branch_cc(branch: str | None) -> str | None:
	return frappe.db.get_value("Branch", branch, "clinic_cost_center") if branch else None


def appointment_counts(from_date, to_date, branch=None, practitioner=None) -> dict[str, int]:
	a = DocType("Clinic Appointment")
	q = (
		frappe.qb.from_(a)
		.select(a.status, Count(a.name).as_("n"))
		.where(a.appointment_date.between(from_date, to_date))
		.groupby(a.status)
	)
	if branch:
		q = q.where(a.branch == branch)
	if practitioner:
		q = q.where(a.practitioner == practitioner)
	return {r.status: r.n for r in q.run(as_dict=True)}


def revenue(from_date, to_date, branch=None) -> dict:
	si = DocType("Sales Invoice")
	q = (
		frappe.qb.from_(si)
		.select(
			IfNull(Sum(si.net_total), 0).as_("net"),
			IfNull(Sum(si.outstanding_amount), 0).as_("outstanding"),
			Count(si.name).as_("count"),
		)
		.where(
			(si.docstatus == 1)
			& (si.clinic_patient.isnotnull())
			& (si.posting_date.between(from_date, to_date))
		)
	)
	cc = _branch_cc(branch)
	if cc:
		q = q.where(si.cost_center == cc)
	row = q.run(as_dict=True)[0]
	return {"net": flt(row.net), "outstanding": flt(row.outstanding), "count": row.count}


def outstanding_total(branch=None) -> float:
	si = DocType("Sales Invoice")
	q = (
		frappe.qb.from_(si)
		.select(IfNull(Sum(si.outstanding_amount), 0))
		.where((si.docstatus == 1) & (si.clinic_patient.isnotnull()) & (si.outstanding_amount > 0))
	)
	cc = _branch_cc(branch)
	if cc:
		q = q.where(si.cost_center == cc)
	return flt(q.run()[0][0])


def new_vs_returning(from_date, to_date, branch=None) -> dict:
	a = DocType("Clinic Appointment")
	first = (
		frappe.qb.from_(a)
		.select(a.patient, Min(a.appointment_date).as_("first_visit"))
		.where(a.status == "Completed")
		.groupby(a.patient)
	)
	if branch:
		first = first.where(a.branch == branch)
	rows = first.run(as_dict=True)
	f, t = getdate(from_date), getdate(to_date)
	visited = set(
		frappe.qb.from_(a)
		.select(a.patient)
		.distinct()
		.where((a.status == "Completed") & (a.appointment_date.between(from_date, to_date)))
		.run(pluck=True)
	)
	new = sum(1 for r in rows if r.patient in visited and f <= getdate(r.first_visit) <= t)
	return {"new": new, "returning": max(len(visited) - new, 0)}


def queue_counts(branch=None) -> dict[str, int]:
	from clinic_hub.services.tokens import business_date

	q = DocType("Clinic Queue Token")
	query = (
		frappe.qb.from_(q)
		.select(q.state, Count(q.name).as_("n"))
		.where(q.token_date == business_date())
		.groupby(q.state)
	)
	if branch:
		query = query.where(q.branch == branch)
	return {r.state: r.n for r in query.run(as_dict=True)}


def lab_pending() -> int:
	return frappe.db.count(
		"Clinic Lab Order", {"status": ("in", ["Ordered", "Sample Collected", "In Progress"])}
	)


def utilisation(from_date, to_date, branch=None, limit: int = 20) -> list[dict]:
	"""Booked share of available slots, per practitioner. Loops over practitioners, not documents."""
	filters = {"active": 1}
	if branch:
		filters["default_branch"] = branch
	out = []
	for p in frappe.get_all(
		"Clinic Practitioner", filters=filters, fields=["name", "practitioner_name"], limit=limit
	):
		slots = booking.get_slots(p.name, from_date, to_date, include_past=True)
		total = sum(s.capacity for s in slots)
		booked = sum(min(s.booked, s.capacity) for s in slots)
		out.append(
			{
				"practitioner": p.name,
				"practitioner_name": p.practitioner_name,
				"slots": total,
				"booked": booked,
				"utilisation": round(100.0 * booked / total, 1) if total else 0.0,
			}
		)
	return sorted(out, key=lambda r: r["utilisation"], reverse=True)


def summary(from_date=None, to_date=None, branch=None) -> dict:
	from clinic_hub.services import pharmacy
	from clinic_hub.utils.common import feature_enabled

	from_date = from_date or nowdate()
	to_date = to_date or from_date
	today_counts = appointment_counts(nowdate(), nowdate(), branch)
	range_counts = appointment_counts(from_date, to_date, branch)
	finished = range_counts.get("Completed", 0) + range_counts.get("No Show", 0)
	cancelled = range_counts.get("Cancelled", 0)
	total = sum(range_counts.values())
	data = {
		"appointments_today": {"total": sum(today_counts.values()), "by_status": today_counts},
		"no_show_rate": {
			"rate": round(100.0 * range_counts.get("No Show", 0) / finished, 1) if finished else 0.0,
			"cancellation_rate": round(100.0 * cancelled / total, 1) if total else 0.0,
		},
		"queue": queue_counts(branch),
		"outstanding": {"amount": outstanding_total(branch)},
		"new_patients": new_vs_returning(from_date, to_date, branch),
		"lab_pending": {"count": lab_pending()},
	}
	if (
		"Clinic Accountant" in frappe.get_roles()
		or "Clinic Admin" in frappe.get_roles()
		or "System Manager" in frappe.get_roles()
	):
		data["revenue"] = revenue(from_date, to_date, branch)
	if feature_enabled("enable_pharmacy"):
		data["low_stock"] = {"count": len(pharmacy.low_stock())}
		data["near_expiry"] = {"count": len(pharmacy.near_expiry())}
	return data
