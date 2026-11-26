from __future__ import annotations

import frappe
from frappe import _

from clinic_hub.api import clean_choice, clean_date, clean_link, require_roles
from clinic_hub.constants import ROLE_ADMIN
from clinic_hub.services import theme
from clinic_hub.services import ui_config as svc
from clinic_hub.utils.common import ensure_not_stale

PRESET = svc.PRESET


@frappe.whitelist(methods=["GET"], allow_guest=True)
def get_ui_config(branch: str | None = None) -> dict:
	"""Merged config: Global -> Branch -> Role -> user preference. Guests receive the global layer only."""
	if branch and (frappe.session.user == "Guest" or not frappe.db.exists("Branch", branch)):
		branch = None
	try:
		return svc.get_config(branch=branch)
	except Exception:
		frappe.log_error(title="Clinic Hub: UI config failed")
		data = theme.derive(theme.resolve_for_roles(theme.load_defaults(), frappe.get_roles()))
		data["fallback"] = True
		return data


@frappe.whitelist(methods=["GET"])
def get_defaults() -> dict:
	return theme.load_defaults()


@frappe.whitelist(methods=["POST"])
def set_user_preference(color_mode: str | None = None, density: str | None = None) -> dict:
	return svc.set_user_preference(color_mode, density)


# ------------------------------------------------------------------ admin panel
@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def validate_draft(layer: dict | str) -> dict:
	"""Live-preview validation without saving: errors plus contrast warnings with suggestions."""
	layer = frappe.parse_json(layer) or {}
	clean, result = theme.validate_layer(layer, svc.uploaded_fonts())
	return {**result.as_dict(), "clean": clean}


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_ADMIN)
def list_presets() -> list[dict]:
	return frappe.get_all(
		PRESET,
		fields=[
			"name",
			"description",
			"scope",
			"branch",
			"role",
			"is_active",
			"version_number",
			"activate_on",
			"modified",
		],
		order_by="scope asc, modified desc",
	)


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_ADMIN)
def get_preset(name: str) -> dict:
	doc = frappe.get_doc(PRESET, clean_link(PRESET, name))
	data = svc.export_preset(doc)
	data.update(
		{
			"name": doc.name,
			"is_active": doc.is_active,
			"version_number": doc.version_number,
			"modified": str(doc.modified),
			"activate_on": doc.activate_on,
		}
	)
	return data


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def save_preset(data: dict | str, modified: str | None = None) -> dict:
	data = frappe.parse_json(data) or {}
	name = data.get("name") or data.get("preset_name")
	if not name:
		frappe.throw(_("preset_name is required"))
	if frappe.db.exists(PRESET, name):
		doc = frappe.get_doc(PRESET, name, for_update=True)
		ensure_not_stale(doc, modified)
	else:
		doc = frappe.new_doc(PRESET)
		doc.preset_name = name
	svc.apply_export(doc, data)
	if "is_active" in data:
		doc.is_active = 1 if data["is_active"] else 0
	doc.check_permission("write" if not doc.is_new() else "create")
	doc.save()
	return get_preset(doc.name)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def duplicate_preset(name: str, new_name: str) -> dict:
	if not new_name or len(new_name) > 140:
		frappe.throw(_("Enter a name for the copy"))
	return get_preset(svc.duplicate(clean_link(PRESET, name), new_name.strip()))


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def activate_preset(name: str) -> dict:
	svc.activate(clean_link(PRESET, name))
	return get_preset(name)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def schedule_preset(name: str, activate_on: str | None = None) -> dict:
	doc = frappe.get_doc(PRESET, clean_link(PRESET, name))
	doc.activate_on = clean_date(activate_on, "activate_on") if activate_on else None
	doc.save()
	return get_preset(doc.name)


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_ADMIN)
def export_preset(name: str) -> dict:
	return svc.export_preset(frappe.get_doc(PRESET, clean_link(PRESET, name)))


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def import_preset(data: dict | str, overwrite: int = 0) -> dict:
	data = frappe.parse_json(data)
	return get_preset(svc.import_preset(data, bool(int(overwrite or 0))))


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def reset_preset(name: str) -> dict:
	svc.reset_to_defaults(clean_link(PRESET, name))
	return get_preset(name)


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_ADMIN)
def list_versions(name: str) -> list[dict]:
	return frappe.get_all(
		svc.VERSION,
		filters={"preset": clean_link(PRESET, name)},
		fields=["name", "version_number", "saved_by", "saved_on"],
		order_by="version_number desc",
		limit=200,
	)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def rollback_preset(name: str, version_number: int) -> dict:
	svc.rollback(clean_link(PRESET, name), int(version_number))
	return get_preset(name)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def delete_preset(name: str) -> dict:
	frappe.delete_doc(PRESET, clean_link(PRESET, name))
	return {"ok": True}


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_ADMIN)
def get_ui_settings() -> dict:
	doc = frappe.get_doc("Clinic UI Settings")
	return {
		k: doc.get(k)
		for k in ("active_preset", "allow_user_dark_mode", "allow_user_density", "maintenance_banner")
	} | {"modified": str(doc.modified)}


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ADMIN)
def save_ui_settings(data: dict | str) -> dict:
	data = frappe.parse_json(data) or {}
	doc = frappe.get_doc("Clinic UI Settings")
	if "active_preset" in data:
		doc.active_preset = clean_link(PRESET, data["active_preset"], required=False)
	for key in ("allow_user_dark_mode", "allow_user_density"):
		if key in data:
			doc.set(key, 1 if data[key] else 0)
	if "maintenance_banner" in data:
		doc.maintenance_banner = data["maintenance_banner"] or None
	doc.save()
	return get_ui_settings()


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_ADMIN)
def schema() -> dict:
	"""Allowed values for the panel's controls (keeps the SPA in sync with the server)."""
	return {
		"color_keys": theme.COLOR_KEYS,
		"fonts": list(theme.FONT_STACKS),
		"uploaded_fonts": list(svc.uploaded_fonts()),
		"shadows": theme.SHADOWS,
		"densities": theme.DENSITIES,
		"nav_styles": theme.NAV_STYLES,
		"widgets": theme.WIDGETS,
		"menu_keys": theme.MENU_KEYS,
		"badge_styles": theme.BADGE_STYLES,
		"min_contrast": theme.MIN_CONTRAST,
		"roles": frappe.get_all("Role", filters={"disabled": 0, "desk_access": 1}, pluck="name"),
		"branches": frappe.get_all("Branch", pluck="name"),
	}
