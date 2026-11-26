from __future__ import annotations

import frappe
from frappe import _

from clinic_hub.constants import DESK_ROLES, ROLE_PORTAL


def boot() -> dict:
	"""Startup data embedded in /clinic (www/clinic.py) and refreshable via get_boot."""
	user = frappe.session.user
	roles = [r for r in frappe.get_roles(user) if r not in ("All", "Guest")]
	s = frappe.get_cached_doc("Clinic Settings")
	data = {
		"user": user,
		"is_guest": user == "Guest",
		"full_name": frappe.utils.get_fullname(user) if user != "Guest" else None,
		"user_image": frappe.db.get_value("User", user, "user_image") if user != "Guest" else None,
		"roles": roles,
		"is_staff": bool(set(roles) & {*DESK_ROLES, "System Manager"}),
		"is_portal": ROLE_PORTAL in roles,
		"site_name": frappe.local.site,
		"lang": frappe.local.lang or "en",
		"currency": frappe.db.get_value("Company", s.default_company, "default_currency")
		if s.default_company
		else None,
		"company": s.default_company,
		"features": {
			"pharmacy": bool(s.enable_pharmacy),
			"lab": bool(s.enable_lab),
			"packages": bool(s.enable_packages),
			"video": bool(s.enable_video),
			"portal": bool(s.enable_portal),
			"public_booking": bool(s.enable_public_booking),
		},
		"practitioner": None,
		"patient": None,
		"branches": [],
		"socketio_port": frappe.conf.socketio_port,
	}
	if user != "Guest":
		data["practitioner"] = frappe.db.get_value("Clinic Practitioner", {"user": user}, "name")
		data["patient"] = frappe.db.get_value("Clinic Patient", {"user": user}, "name")
		if data["is_staff"]:
			data["branches"] = frappe.get_all("Branch", pluck="name", limit=200)
	return data


@frappe.whitelist(methods=["GET"], allow_guest=True)
def get_boot() -> dict:
	data = boot()
	if frappe.conf.developer_mode:
		# The built page embeds the token; only the Vite dev server needs it from here.
		data["csrf_token"] = frappe.sessions.get_csrf_token()
	return data


@frappe.whitelist(methods=["GET"], allow_guest=True)
def get_translations(lang: str | None = None) -> dict:
	from frappe.translate import get_all_translations

	lang = lang or frappe.local.lang or "en"
	if lang not in frappe.get_all("Language", filters={"enabled": 1}, pluck="name") and lang != "en":
		frappe.throw(_("Unknown language"))
	return get_all_translations(lang) or {}
