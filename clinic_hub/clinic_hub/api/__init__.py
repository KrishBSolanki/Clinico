"""Whitelisted HTTP API for the Clinic UI. Every method checks permissions server side,
validates its inputs, and returns plain JSON."""

from __future__ import annotations

import re
from functools import wraps

import frappe
from frappe import _
from frappe.utils import cint, getdate

from clinic_hub.constants import ROLE_ADMIN

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?$")


def require_roles(*roles: str):
	allowed = {*roles, ROLE_ADMIN, "System Manager", "Administrator"}

	def deco(fn):
		@wraps(fn)
		def inner(*args, **kwargs):
			if not allowed & set(frappe.get_roles()):
				raise frappe.PermissionError(_("You are not permitted to do this"))
			return fn(*args, **kwargs)

		return inner

	return deco


def clean_date(value, field: str = "date") -> str:
	if not value or not DATE_RE.match(str(value)[:10]):
		frappe.throw(_("{0} must be a date in YYYY-MM-DD format").format(field))
	try:
		return str(getdate(str(value)[:10]))
	except Exception:
		frappe.throw(_("{0} is not a valid date").format(field))


def clean_time(value, field: str = "time") -> str:
	if not value or not TIME_RE.match(str(value)):
		frappe.throw(_("{0} must be a time in HH:MM format").format(field))
	h, m = (int(x) for x in str(value).split(":")[:2])
	if not (0 <= h < 24 and 0 <= m < 60):
		frappe.throw(_("{0} is not a valid time").format(field))
	return f"{h:02d}:{m:02d}:00"


def clean_link(doctype: str, value, field: str | None = None, required: bool = True) -> str | None:
	if value in (None, ""):
		if required:
			frappe.throw(_("{0} is required").format(field or doctype))
		return None
	value = str(value)
	if len(value) > 140 or not frappe.db.exists(doctype, value):
		frappe.throw(
			_("{0} {1} not found").format(_(doctype), frappe.utils.escape_html(value)),
			frappe.DoesNotExistError,
		)
	return value


def clean_choice(value, choices, field: str, default=None):
	if value in (None, ""):
		return default
	if value not in choices:
		frappe.throw(_("{0} must be one of: {1}").format(field, ", ".join(choices)))
	return value


def clean_limit(value, default: int = 50, maximum: int = 500) -> int:
	return max(1, min(cint(value) or default, maximum))


def date_range(from_date, to_date, max_days: int = 92) -> tuple[str, str]:
	f, t = clean_date(from_date, "from_date"), clean_date(to_date or from_date, "to_date")
	if getdate(t) < getdate(f):
		frappe.throw(_("to_date is before from_date"))
	if (getdate(t) - getdate(f)).days > max_days:
		frappe.throw(_("Date range is limited to {0} days").format(max_days))
	return f, t
