"""Cached practitioner schedules plus holiday and leave lookups (rule 11: caching)."""

from __future__ import annotations

import frappe
from frappe.query_builder import DocType
from frappe.utils import add_days, getdate

from clinic_hub.constants import CACHE_HOLIDAYS, CACHE_SCHEDULE

TTL = 6 * 3600


def _key(practitioner: str) -> str:
	return f"{CACHE_SCHEDULE}:{practitioner}"


def get_schedules(practitioner: str) -> list[dict]:
	cached = frappe.cache.get_value(_key(practitioner))
	if cached is not None:
		return cached
	out = []
	for name in frappe.get_all(
		"Clinic Practitioner Schedule", filters={"practitioner": practitioner, "is_active": 1}, pluck="name"
	):
		doc = frappe.get_doc("Clinic Practitioner Schedule", name)
		out.append(
			{
				"name": doc.name,
				"valid_from": str(doc.valid_from) if doc.valid_from else None,
				"valid_to": str(doc.valid_to) if doc.valid_to else None,
				"slots": [
					_row(r, ("weekday", "start_time", "end_time", "slot_minutes", "room", "max_overbook"))
					for r in doc.slots
				],
				"breaks": [_row(r, ("weekday", "start_time", "end_time")) for r in doc.breaks],
				"exceptions": [
					_row(r, ("exception_date", "full_day", "start_time", "end_time")) for r in doc.exceptions
				],
			}
		)
	frappe.cache.set_value(_key(practitioner), out, expires_in_sec=TTL)
	return out


def _row(row, fields) -> dict:
	return {
		f: (
			str(row.get(f))
			if row.get(f) is not None and f in ("start_time", "end_time", "exception_date")
			else row.get(f)
		)
		for f in fields
	}


def clear_practitioner(practitioner: str) -> None:
	frappe.cache.delete_value(_key(practitioner))
	frappe.cache.delete_value(f"{CACHE_HOLIDAYS}:{practitioner}")


def clear_all(*args, **kwargs) -> None:
	frappe.cache.delete_keys(CACHE_SCHEDULE)
	frappe.cache.delete_keys(CACHE_HOLIDAYS)


def on_leave_change(doc, method=None) -> None:
	practitioner = frappe.db.get_value("Clinic Practitioner", {"employee": doc.employee}, "name")
	if practitioner:
		clear_practitioner(practitioner)


def blocked_dates(practitioner: str, from_date, to_date) -> set[str]:
	"""Holidays from the Employee (or Company) Holiday List plus approved Leave Applications."""
	info = (
		frappe.db.get_value("Clinic Practitioner", practitioner, ["employee", "company"], as_dict=True) or {}
	)
	from_date, to_date = getdate(from_date), getdate(to_date)
	out: set[str] = set()

	holiday_list = None
	if info.get("employee"):
		holiday_list = frappe.db.get_value("Employee", info["employee"], "holiday_list")
	if not holiday_list:
		company = info.get("company") or frappe.db.get_single_value("Clinic Settings", "default_company")
		if company:
			holiday_list = frappe.db.get_value("Company", company, "default_holiday_list")
	if holiday_list:
		holiday = DocType("Holiday")
		rows = (
			frappe.qb.from_(holiday)
			.select(holiday.holiday_date)
			.where((holiday.parent == holiday_list) & (holiday.holiday_date.between(from_date, to_date)))
		).run(pluck=True)
		out.update(str(d) for d in rows)

	if info.get("employee") and frappe.db.exists("DocType", "Leave Application"):
		leave = DocType("Leave Application")
		rows = (
			frappe.qb.from_(leave)
			.select(leave.from_date, leave.to_date)
			.where(
				(leave.employee == info["employee"])
				& (leave.status == "Approved")
				& (leave.docstatus == 1)
				& (leave.from_date <= to_date)
				& (leave.to_date >= from_date)
			)
		).run(as_dict=True)
		for r in rows:
			day = max(getdate(r.from_date), from_date)
			end = min(getdate(r.to_date), to_date)
			while day <= end:
				out.add(str(day))
				day = getdate(add_days(day, 1))
	return out
