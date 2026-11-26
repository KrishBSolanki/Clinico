"""Master UI Panel: presets -> one merged UI config per user (Global, Branch, Role, user).

Only validated tokens are accepted (services/theme.py). The merged config is cached
per (branch, roles, language) and invalidated on every preset or settings change,
which also publishes `clinic_ui_updated` so open sessions re-apply without reload.
"""

from __future__ import annotations

import hashlib
import json

import frappe
from frappe import _
from frappe.utils import cint, now_datetime, nowdate

from clinic_hub.constants import CACHE_UI
from clinic_hub.exceptions import InvalidThemeError
from clinic_hub.services import realtime, theme
from clinic_hub.utils.common import parse_json

PRESET = "Clinic UI Preset"
VERSION = "Clinic UI Preset Version"
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".ico")
MAX_IMAGE_BYTES = 2 * 1024 * 1024
MAX_FONT_BYTES = 500 * 1024
BRANDING_FIELDS = ("clinic_name", "logo_light", "logo_dark", "favicon", "hero_image", "print_header_image")
EXPORT_FIELDS = (
	"preset_name",
	"description",
	"scope",
	"branch",
	"role",
	"theme_tokens",
	"layout_options",
	*BRANDING_FIELDS,
)
CHILD_TABLES = {
	"widgets": ("widget", "role", "enabled", "position", "width", "height"),
	"label_overrides": ("source_label", "target_label", "language"),
	"visibility_rules": ("role", "target_type", "target", "hidden"),
	"status_styles": ("status", "color", "style"),
}


# ------------------------------------------------------------------ layer building
def preset_layer(doc, roles: list[str] | None = None, lang: str | None = None) -> dict:
	"""Preset document -> config layer. roles=None keeps every role-scoped row (used for validation)."""
	tokens = parse_json(doc.theme_tokens, {}) or {}
	layer: dict = {}
	palette = {m: tokens[m] for m in theme.MODES if isinstance(tokens.get(m), dict) and tokens[m]}
	if palette:
		layer["tokens"] = palette
	for key in ("typography", "shape"):
		if tokens.get(key):
			layer[key] = tokens[key]
	unknown = set(tokens) - {*theme.MODES, "typography", "shape"}
	if unknown:
		layer["__unknown__"] = sorted(unknown)
	layout = parse_json(doc.layout_options, {}) or {}
	if layout:
		layer["layout"] = layout
	if doc.get("widgets"):
		layer["widgets"] = [
			{
				"widget": w.widget,
				"enabled": bool(w.enabled),
				"position": cint(w.position),
				"width": cint(w.width) or 1,
				"height": cint(w.height) or 1,
				"roles": [w.role] if w.role else [],
			}
			for w in doc.widgets
		]
	labels = {
		r.source_label: r.target_label
		for r in doc.get("label_overrides") or []
		if not r.language or lang is None or r.language == lang
	}
	if labels:
		layer["labels"] = labels
	hidden: dict[str, list[str]] = {"menu": [], "field": [], "action": []}
	for r in doc.get("visibility_rules") or []:
		if r.hidden and (roles is None or not r.role or r.role in roles):
			hidden[(r.target_type or "Menu").lower()].append(r.target)
	if any(hidden.values()):
		layer["hidden"] = hidden
	styles = {
		s.status: {"color": s.color, "style": (s.style or "Soft").lower()}
		for s in doc.get("status_styles") or []
	}
	if styles:
		layer["status_styles"] = styles
	branding = {f: doc.get(f) for f in BRANDING_FIELDS if doc.get(f)}
	if branding:
		layer["branding"] = branding
	return layer


def uploaded_fonts() -> tuple[str, ...]:
	return tuple(frappe.get_all("Clinic UI Font", pluck="name"))


def validate_preset(doc) -> None:
	layer = preset_layer(doc)
	unknown = layer.pop("__unknown__", None)
	clean, result = theme.validate_layer(layer, uploaded_fonts())
	if unknown:
		result.errors.append(_("Unknown theme token groups: {0}").format(", ".join(unknown)))
	for field in BRANDING_FIELDS[1:]:
		_validate_image(doc.get(field), field, result)
	if result.errors or result.contrast:
		lines = [frappe.bold(_("The preset was not saved."))]
		lines += [frappe.utils.escape_html(e) for e in result.errors]
		for c in result.contrast:
			lines.append(
				_("{0} mode: '{1}' on '{2}' has contrast {3}:1 (minimum {4}:1). Suggested fix: {5}").format(
					c["mode"], c["token"], c["against"], c["ratio"], c["required"], c["suggestion"]
				)
			)
		frappe.throw("<br>".join(lines), InvalidThemeError, title=_("Invalid UI preset"))
	# write back normalised values (upper-case hex, coerced numbers)
	tokens = parse_json(doc.theme_tokens, {}) or {}
	for mode in theme.MODES:
		if clean.get("tokens", {}).get(mode):
			tokens[mode] = {**(tokens.get(mode) or {}), **clean["tokens"][mode]}
	for key in ("typography", "shape"):
		if key in clean:
			tokens[key] = clean[key]
	doc.theme_tokens = json.dumps(tokens, indent=1, sort_keys=True) if tokens else None
	if "layout" in clean:
		doc.layout_options = json.dumps(clean["layout"], indent=1, sort_keys=True)


def _validate_image(url: str | None, field: str, result: theme.ValidationResult) -> None:
	if not url:
		return
	if not url.lower().endswith(IMAGE_EXTENSIONS):
		result.errors.append(_("{0}: only PNG, JPG, WEBP or ICO images are allowed").format(field))
		return
	size = frappe.db.get_value("File", {"file_url": url}, "file_size")
	if size is None:
		result.errors.append(_("{0}: upload the image through the panel first").format(field))
	elif cint(size) > MAX_IMAGE_BYTES:
		result.errors.append(_("{0}: image must be 2 MB or smaller").format(field))


def validate_font(doc) -> None:
	if not (doc.font_file or "").lower().endswith(".woff2"):
		frappe.throw(_("Only WOFF2 font files are allowed"), InvalidThemeError)
	size = frappe.db.get_value("File", {"file_url": doc.font_file}, "file_size")
	if size is not None and cint(size) > MAX_FONT_BYTES:
		frappe.throw(_("Font files must be 500 KB or smaller"), InvalidThemeError)
	if not theme.FONT_NAME_RE.match(doc.font_name or ""):
		frappe.throw(_("Font name may contain letters, digits, spaces and hyphens only"), InvalidThemeError)


# ------------------------------------------------------------------ config delivery
def _active_presets(branch: str | None, roles: list[str]) -> list:
	names: list[str] = []
	ui = frappe.get_cached_doc("Clinic UI Settings")
	global_name = (
		ui.active_preset if ui.active_preset and frappe.db.exists(PRESET, ui.active_preset) else None
	)
	global_name = global_name or frappe.db.get_value(PRESET, {"scope": "Global", "is_active": 1}, "name")
	if global_name:
		names.append(global_name)
	if branch:
		b = frappe.db.get_value(PRESET, {"scope": "Branch", "branch": branch, "is_active": 1}, "name")
		if b:
			names.append(b)
	names += frappe.get_all(
		PRESET,
		filters={"scope": "Role", "is_active": 1, "role": ("in", roles or [""])},
		order_by="modified asc",
		pluck="name",
	)
	return [frappe.get_cached_doc(PRESET, n) for n in names]


def _cache_key(branch: str | None, roles: list[str], lang: str) -> str:
	digest = hashlib.sha1("|".join(sorted(roles)).encode()).hexdigest()[:12]
	return f"{CACHE_UI}:{branch or '-'}:{digest}:{lang}"


def get_config(user: str | None = None, branch: str | None = None) -> dict:
	user = user or frappe.session.user
	roles = frappe.get_roles(user)
	lang = frappe.local.lang or "en"
	key = _cache_key(branch, roles, lang)
	config = frappe.cache.get_value(key)
	if config is None:
		presets = _active_presets(branch, roles)
		layers = [preset_layer(p, roles, lang) for p in presets]
		for layer in layers:
			layer.pop("__unknown__", None)
		merged = theme.merge_layers(layers)
		merged = theme.resolve_for_roles(merged, roles)
		ui = frappe.get_cached_doc("Clinic UI Settings")
		merged["settings"] = {
			"allow_user_dark_mode": bool(ui.allow_user_dark_mode),
			"allow_user_density": bool(ui.allow_user_density),
			"maintenance_banner": ui.maintenance_banner or "",
		}
		merged["fonts"] = [
			{"name": f.name, "url": f.font_file, "weight": f.weight, "style": f.style}
			for f in frappe.get_all("Clinic UI Font", fields=["name", "font_file", "weight", "style"])
		]
		merged["presets"] = [p.name for p in presets]
		merged["version"] = max([cint(p.version_number) for p in presets] or [0])
		config = theme.derive(merged)
		frappe.cache.set_value(key, config, expires_in_sec=24 * 3600)

	config = json.loads(json.dumps(config))  # never mutate the cached object
	pref = (
		frappe.db.get_value("Clinic UI User Preference", user, ["color_mode", "density"], as_dict=True)
		if user != "Guest"
		else None
	)
	if pref:
		if config["settings"]["allow_user_dark_mode"] and pref.color_mode:
			config["user"]["color_mode"] = pref.color_mode.lower()
		if config["settings"]["allow_user_density"] and pref.density and pref.density != "Default":
			config["user"]["density"] = pref.density.lower()
			config["shape"]["density"] = pref.density.lower()
	return config


def active_branding() -> dict:
	key = f"{CACHE_UI}:branding"
	cached = frappe.cache.get_value(key)
	if cached is None:
		presets = _active_presets(None, [])
		cached = theme.merge_layers([preset_layer(p, [], None) for p in presets[:1]])["branding"]
		frappe.cache.set_value(key, cached, expires_in_sec=24 * 3600)
	return cached


def invalidate(preset: str | None = None, version: int | None = None) -> None:
	frappe.cache.delete_keys(CACHE_UI)
	realtime.ui_changed(preset, version)


def set_user_preference(color_mode: str | None = None, density: str | None = None) -> dict:
	user = frappe.session.user
	if user == "Guest":
		raise frappe.PermissionError
	if color_mode and color_mode not in ("System", "Light", "Dark"):
		frappe.throw(_("Invalid colour mode"))
	if density and density not in ("Default", "Compact", "Comfortable", "Spacious"):
		frappe.throw(_("Invalid density"))
	if frappe.db.exists("Clinic UI User Preference", user):
		doc = frappe.get_doc("Clinic UI User Preference", user)
	else:
		doc = frappe.new_doc("Clinic UI User Preference")
		doc.user = user
	if color_mode:
		doc.color_mode = color_mode
	if density:
		doc.density = density
	doc.save(ignore_permissions=True)
	return {"color_mode": doc.color_mode, "density": doc.density}


# ------------------------------------------------------------------ preset lifecycle
def export_preset(doc) -> dict:
	data = {f: doc.get(f) for f in EXPORT_FIELDS}
	for key in ("theme_tokens", "layout_options"):
		data[key] = parse_json(data[key], {}) or {}
	for table, fields in CHILD_TABLES.items():
		data[table] = [{f: row.get(f) for f in fields} for row in doc.get(table) or []]
	data["schema_version"] = theme.load_defaults()["schema_version"]
	return data


def apply_export(doc, data: dict) -> None:
	if not isinstance(data, dict):
		frappe.throw(_("Preset import must be a JSON object"))
	for f in EXPORT_FIELDS:
		if f == "preset_name" and not doc.is_new():
			continue
		if f in data:
			value = data[f]
			doc.set(
				f,
				json.dumps(value)
				if f in ("theme_tokens", "layout_options") and isinstance(value, (dict, list))
				else value,
			)
	for table, fields in CHILD_TABLES.items():
		if table in data:
			doc.set(table, [])
			for row in data[table] or []:
				doc.append(table, {f: row.get(f) for f in fields if f in row})


def snapshot(doc) -> None:
	frappe.get_doc(
		{
			"doctype": VERSION,
			"preset": doc.name,
			"version_number": doc.version_number,
			"saved_by": frappe.session.user,
			"saved_on": now_datetime(),
			"snapshot": json.dumps(export_preset(doc), default=str),
		}
	).insert(ignore_permissions=True)


def enforce_single_active(doc) -> None:
	if not doc.is_active:
		return
	filters = {"scope": doc.scope, "is_active": 1, "name": ("!=", doc.name)}
	if doc.scope == "Branch":
		filters["branch"] = doc.branch
	elif doc.scope == "Role":
		filters["role"] = doc.role
	for other in frappe.get_all(PRESET, filters=filters, pluck="name"):
		frappe.db.set_value(PRESET, other, "is_active", 0)
	if doc.scope == "Global":
		frappe.db.set_single_value("Clinic UI Settings", "active_preset", doc.name)


def activate(name: str) -> None:
	doc = frappe.get_doc(PRESET, name)
	doc.is_active = 1
	doc.activate_on = None
	doc.save()


def duplicate(name: str, new_name: str) -> str:
	src = frappe.get_doc(PRESET, name)
	data = export_preset(src)
	data["preset_name"] = new_name
	doc = frappe.new_doc(PRESET)
	doc.preset_name = new_name
	apply_export(doc, data)
	doc.is_active = 0
	doc.insert()
	return doc.name


def import_preset(data: dict, overwrite: bool = False) -> str:
	name = (data or {}).get("preset_name")
	if not name:
		frappe.throw(_("preset_name is required"))
	if frappe.db.exists(PRESET, name):
		if not overwrite:
			frappe.throw(_("Preset {0} already exists").format(name), frappe.DuplicateEntryError)
		doc = frappe.get_doc(PRESET, name)
	else:
		doc = frappe.new_doc(PRESET)
		doc.preset_name = name
	apply_export(doc, data)
	doc.save()
	return doc.name


def reset_to_defaults(name: str) -> None:
	doc = frappe.get_doc(PRESET, name)
	d = theme.load_defaults()
	doc.theme_tokens = json.dumps({**d["tokens"], "typography": d["typography"], "shape": d["shape"]})
	doc.layout_options = json.dumps(d["layout"])
	for table in CHILD_TABLES:
		doc.set(table, [])
	for f in BRANDING_FIELDS:
		doc.set(f, None)
	doc.save()


def rollback(name: str, version_number: int) -> None:
	version = frappe.db.get_value(
		VERSION, {"preset": name, "version_number": cint(version_number)}, "snapshot"
	)
	if not version:
		frappe.throw(_("Version {0} of {1} not found").format(version_number, name))
	doc = frappe.get_doc(PRESET, name)
	apply_export(doc, parse_json(version, {}))
	doc.flags.rollback_from = version_number
	doc.save()


def activate_scheduled_presets() -> None:
	for name in frappe.get_all(
		PRESET, filters={"activate_on": ("<=", nowdate()), "is_active": 0}, pluck="name"
	):
		activate(name)


def ensure_default_preset() -> str:
	name = "Clinic Default"
	if not frappe.db.exists(PRESET, name):
		d = theme.load_defaults()
		doc = frappe.get_doc(
			{
				"doctype": PRESET,
				"preset_name": name,
				"description": "Bundled default theme",
				"scope": "Global",
				"is_active": 1,
				"theme_tokens": json.dumps(
					{**d["tokens"], "typography": d["typography"], "shape": d["shape"]}
				),
				"layout_options": json.dumps(d["layout"]),
			}
		)
		doc.insert(ignore_permissions=True)
	if not frappe.db.get_single_value("Clinic UI Settings", "active_preset"):
		frappe.db.set_single_value("Clinic UI Settings", "active_preset", name)
	return name
