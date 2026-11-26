"""Frappe-aware helpers shared by services and API modules."""

from __future__ import annotations

import json
from typing import Any

import frappe
from frappe import _
from frappe.utils import get_datetime

from clinic_hub.exceptions import StaleDocumentError


def settings():
	"""Clinic Settings (cached single; Frappe invalidates it on save)."""
	return frappe.get_cached_doc("Clinic Settings")


def ensure_not_stale(doc, client_modified: str | None) -> None:
	"""Optimistic concurrency: reject writes based on an outdated copy."""
	if not client_modified:
		return
	if get_datetime(doc.modified).replace(microsecond=0) != get_datetime(client_modified).replace(
		microsecond=0
	):
		frappe.throw(
			_("{0} {1} was changed by someone else. Reload and try again.").format(_(doc.doctype), doc.name),
			StaleDocumentError,
		)


def parse_json(value: Any, default: Any = None) -> Any:
	if value is None or value == "":
		return default
	if isinstance(value, (dict, list)):
		return value
	try:
		return json.loads(value)
	except (TypeError, ValueError):
		frappe.throw(_("Invalid JSON payload"))


def require_fields(data: dict, *fields: str) -> None:
	missing = [f for f in fields if data.get(f) in (None, "")]
	if missing:
		frappe.throw(_("Missing required fields: {0}").format(", ".join(missing)))


def log(event: str, **ids: Any) -> None:
	"""Structured log line. Pass only document IDs, never personal data."""
	frappe.logger("clinic_hub", allow_site=True).info({"event": event, **ids})


def log_error(title: str, **ids: Any) -> None:
	"""Error Log entry with document IDs only (no names, phone numbers or notes)."""
	frappe.log_error(
		title=f"Clinic Hub: {title}", message=frappe.get_traceback() + "\n" + json.dumps(ids, default=str)
	)


def feature_enabled(flag: str) -> bool:
	return bool(frappe.db.get_single_value("Clinic Settings", flag))


def require_feature(flag: str, label: str) -> None:
	from clinic_hub.exceptions import FeatureDisabledError

	if not feature_enabled(flag):
		frappe.throw(_("{0} is disabled in Clinic Settings").format(_(label)), FeatureDisabledError)


def current_practitioner(user: str | None = None) -> str | None:
	user = user or frappe.session.user
	return frappe.db.get_value("Clinic Practitioner", {"user": user}, "name")


def as_plain(doc) -> dict:
	"""JSON-safe dict for API responses, honouring field-level read permissions."""
	doc.apply_fieldlevel_read_permissions()
	return doc.as_dict(no_default_fields=False, convert_dates_to_str=True)
