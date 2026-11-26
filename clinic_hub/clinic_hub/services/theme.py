"""Theme token schema, validation, WCAG contrast checks and layered merging.

Pure module (no frappe import). The SPA has a TypeScript mirror in
frontend/src/theme/ (contrast.ts, engine.ts) for the live preview; the server is
the authority and re-validates everything on save.
"""

from __future__ import annotations

import copy
import json
import os
import re

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
COLOR_KEYS = (
	"primary",
	"secondary",
	"accent",
	"background",
	"surface",
	"text",
	"muted",
	"border",
	"success",
	"warning",
	"danger",
	"info",
)
MODES = ("light", "dark")
MIN_CONTRAST = 4.5

# Safe font list: system font stacks only (no third-party font CDN, no tracking).
FONT_STACKS = {
	"system": "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
	"humanist": "Seravek, 'Gill Sans Nova', Ubuntu, Calibri, 'DejaVu Sans', source-sans-pro, sans-serif",
	"geometric": "Avenir, Montserrat, Corbel, 'URW Gothic', source-sans-pro, sans-serif",
	"classical": "Optima, Candara, 'Noto Sans', source-sans-pro, sans-serif",
	"transitional": "Charter, 'Bitstream Charter', 'Sitka Text', Cambria, serif",
	"old-style": "'Iowan Old Style', 'Palatino Linotype', 'URW Palladio L', P052, serif",
	"rounded": "ui-rounded, 'Hiragino Maru Gothic ProN', Quicksand, Comfortaa, Manjari, 'Arial Rounded MT', Calibri, source-sans-pro, sans-serif",
	"mono": "ui-monospace, 'Cascadia Code', 'Source Code Pro', Menlo, Consolas, 'DejaVu Sans Mono', monospace",
}
SHADOWS = ("none", "sm", "md", "lg")
DENSITIES = ("compact", "comfortable", "spacious")
NAV_STYLES = ("rail", "topbar")
SIDEBAR_STATES = ("expanded", "collapsed")
BADGE_STYLES = ("soft", "solid", "outline")
WIDGETS = (
	"appointments_today",
	"queue",
	"revenue",
	"no_show_rate",
	"low_stock",
	"near_expiry",
	"outstanding",
	"new_patients",
	"utilisation",
	"lab_pending",
	"upcoming",
)
MENU_KEYS = (
	"dashboard",
	"appointments",
	"reception",
	"patients",
	"consult",
	"billing",
	"pharmacy",
	"lab",
	"reports",
	"master-ui",
	"settings",
	"portal",
)
SAFE_ROUTE_RE = re.compile(r"^/[a-z0-9\-/]*$")
FONT_NAME_RE = re.compile(r"^[A-Za-z0-9 \-]{1,60}$")

_DEFAULTS_PATH = os.path.join(os.path.dirname(__file__), "ui_defaults.json")


def load_defaults() -> dict:
	with open(_DEFAULTS_PATH, encoding="utf-8") as fh:
		return json.load(fh)


# ------------------------------------------------------------------ colour maths
def normalize_hex(value) -> str | None:
	if not isinstance(value, str):
		return None
	m = HEX_RE.match(value.strip())
	if not m:
		return None
	h = m.group(1)
	if len(h) == 3:
		h = "".join(c * 2 for c in h)
	return "#" + h.upper()


def hex_to_rgb(value: str) -> tuple[int, int, int]:
	h = normalize_hex(value)
	if not h:
		raise ValueError(f"Invalid colour: {value!r}")
	return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def rgb_to_hex(rgb: tuple[float, float, float]) -> str:
	return "#" + "".join(f"{max(0, min(255, round(c))):02X}" for c in rgb)


def relative_luminance(value: str) -> float:
	def channel(c: int) -> float:
		s = c / 255.0
		return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

	r, g, b = hex_to_rgb(value)
	return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(fg: str, bg: str) -> float:
	l1, l2 = relative_luminance(fg), relative_luminance(bg)
	hi, lo = max(l1, l2), min(l1, l2)
	return round((hi + 0.05) / (lo + 0.05), 2)


def _mix(a: str, b: str, t: float) -> str:
	ra, rb = hex_to_rgb(a), hex_to_rgb(b)
	return rgb_to_hex(tuple(x + (y - x) * t for x, y in zip(ra, rb, strict=True)))


def suggest_accessible(fg: str, bg: str, target: float = MIN_CONTRAST) -> str:
	"""Closest colour to `fg` (mixing toward black or white) that reaches `target` on `bg`."""
	fg_n, bg_n = normalize_hex(fg), normalize_hex(bg)
	if not fg_n or not bg_n:
		raise ValueError("invalid colour")
	if contrast_ratio(fg_n, bg_n) >= target:
		return fg_n
	toward = "#000000" if relative_luminance(bg_n) > 0.179 else "#FFFFFF"
	for step in range(1, 101):
		candidate = _mix(fg_n, toward, step / 100)
		if contrast_ratio(candidate, bg_n) >= target:
			return candidate
	return toward


def on_color(bg: str) -> str:
	"""Readable text colour (near-black or white) for content placed on `bg`."""
	dark, light = "#111111", "#FFFFFF"
	return dark if contrast_ratio(dark, bg) >= contrast_ratio(light, bg) else light


def to_channels(value: str) -> str:
	r, g, b = hex_to_rgb(value)
	return f"{r} {g} {b}"


# ------------------------------------------------------------------ validation
class ValidationResult:
	def __init__(self):
		self.errors: list[str] = []
		self.contrast: list[dict] = []

	@property
	def ok(self) -> bool:
		return not self.errors and not self.contrast

	def as_dict(self) -> dict:
		return {"ok": self.ok, "errors": self.errors, "contrast": self.contrast}


CONTRAST_PAIRS = (("text", "background"), ("text", "surface"), ("muted", "surface"), ("muted", "background"))


def validate_colors(tokens: dict, result: ValidationResult) -> dict:
	clean: dict = {}
	if not isinstance(tokens, dict):
		result.errors.append("tokens must be an object with 'light' and 'dark'")
		return clean
	for mode in MODES:
		palette = tokens.get(mode) or {}
		if not isinstance(palette, dict):
			result.errors.append(f"tokens.{mode} must be an object")
			continue
		clean[mode] = {}
		for key, value in palette.items():
			if key not in COLOR_KEYS:
				result.errors.append(f"Unknown colour token '{mode}.{key}'")
				continue
			h = normalize_hex(value)
			if not h:
				result.errors.append(f"'{mode}.{key}' is not a valid hex colour: {value!r}")
				continue
			clean[mode][key] = h
	return clean


def suggest_for_all(fg: str, backgrounds: list[str], target: float = MIN_CONTRAST) -> str:
	"""One colour that passes against every background the token is used on."""
	current = fg
	for _ in range(4):
		for bg in backgrounds:
			current = suggest_accessible(current, bg, target)
		if all(contrast_ratio(current, bg) >= target for bg in backgrounds):
			break
	return current


def check_contrast(full_tokens: dict, result: ValidationResult) -> None:
	for mode in MODES:
		palette = full_tokens.get(mode) or {}
		for fg_key, bg_key in CONTRAST_PAIRS:
			fg, bg = palette.get(fg_key), palette.get(bg_key)
			if not fg or not bg:
				continue
			ratio = contrast_ratio(fg, bg)
			if ratio < MIN_CONTRAST:
				result.contrast.append(
					{
						"mode": mode,
						"token": fg_key,
						"against": bg_key,
						"ratio": ratio,
						"required": MIN_CONTRAST,
						"suggestion": suggest_for_all(
							fg, [palette[b] for f, b in CONTRAST_PAIRS if f == fg_key and palette.get(b)]
						),
					}
				)


def _num(value, lo, hi, name, result, integer=False):
	try:
		n = int(value) if integer else float(value)
	except (TypeError, ValueError):
		result.errors.append(f"{name} must be a number")
		return None
	if n < lo or n > hi:
		result.errors.append(f"{name} must be between {lo} and {hi}")
		return None
	return n


def validate_typography(data: dict, result: ValidationResult, uploaded_fonts: tuple[str, ...] = ()) -> dict:
	clean = {}
	if not data:
		return clean
	for key in ("heading_font", "body_font"):
		if key in data:
			v = data[key]
			if v in FONT_STACKS or (v in uploaded_fonts and FONT_NAME_RE.match(str(v))):
				clean[key] = v
			else:
				result.errors.append(f"{key} '{v}' is not in the safe font list or uploaded fonts")
	if "base_size" in data:
		v = _num(data["base_size"], 12, 20, "base_size", result, integer=True)
		if v is not None:
			clean["base_size"] = v
	if "scale" in data:
		v = _num(data["scale"], 1.05, 1.6, "scale", result)
		if v is not None:
			clean["scale"] = v
	for key in ("weight_regular", "weight_medium", "weight_bold"):
		if key in data:
			v = _num(data[key], 300, 900, key, result, integer=True)
			if v is not None:
				clean[key] = v
	return clean


def validate_shape(data: dict, result: ValidationResult) -> dict:
	clean = {}
	if not data:
		return clean
	if "radius" in data:
		v = _num(data["radius"], 0, 24, "radius", result, integer=True)
		if v is not None:
			clean["radius"] = v
	if "border_width" in data:
		v = _num(data["border_width"], 0, 3, "border_width", result, integer=True)
		if v is not None:
			clean["border_width"] = v
	if "shadow" in data:
		if data["shadow"] in SHADOWS:
			clean["shadow"] = data["shadow"]
		else:
			result.errors.append(f"shadow must be one of {', '.join(SHADOWS)}")
	if "density" in data:
		if data["density"] in DENSITIES:
			clean["density"] = data["density"]
		else:
			result.errors.append(f"density must be one of {', '.join(DENSITIES)}")
	return clean


def validate_layout(data: dict, result: ValidationResult) -> dict:
	clean: dict = {}
	if not data:
		return clean
	if "nav_style" in data:
		if data["nav_style"] in NAV_STYLES:
			clean["nav_style"] = data["nav_style"]
		else:
			result.errors.append("nav_style must be 'rail' or 'topbar'")
	if "sidebar_default" in data:
		if data["sidebar_default"] in SIDEBAR_STATES:
			clean["sidebar_default"] = data["sidebar_default"]
		else:
			result.errors.append("sidebar_default must be 'expanded' or 'collapsed'")
	if "dashboard_columns" in data:
		v = _num(data["dashboard_columns"], 1, 6, "dashboard_columns", result, integer=True)
		if v is not None:
			clean["dashboard_columns"] = v
	if "landing" in data:
		landing = data["landing"]
		if not isinstance(landing, dict):
			result.errors.append("landing must map role -> route")
		else:
			clean["landing"] = {}
			for role, route in landing.items():
				if isinstance(route, str) and SAFE_ROUTE_RE.match(route):
					clean["landing"][str(role)] = route
				else:
					result.errors.append(f"landing route for {role} is invalid: {route!r}")
	return clean


def validate_widgets(rows: list, result: ValidationResult) -> list:
	clean = []
	if rows is None:
		return clean
	if not isinstance(rows, list):
		result.errors.append("widgets must be a list")
		return clean
	for i, row in enumerate(rows):
		if not isinstance(row, dict) or row.get("widget") not in WIDGETS:
			result.errors.append(
				f"widgets[{i}]: unknown widget {row.get('widget') if isinstance(row, dict) else row!r}"
			)
			continue
		width = _num(row.get("width", 1), 1, 4, f"widgets[{i}].width", result, integer=True)
		height = _num(row.get("height", 1), 1, 3, f"widgets[{i}].height", result, integer=True)
		position = _num(row.get("position", i + 1), 0, 999, f"widgets[{i}].position", result, integer=True)
		roles = row.get("roles") or []
		if not isinstance(roles, list) or not all(isinstance(r, str) for r in roles):
			result.errors.append(f"widgets[{i}].roles must be a list of role names")
			roles = []
		if None in (width, height, position):
			continue
		clean.append(
			{
				"widget": row["widget"],
				"enabled": bool(row.get("enabled", True)),
				"position": position,
				"width": width,
				"height": height,
				"roles": roles,
			}
		)
	return sorted(clean, key=lambda r: r["position"])


def validate_status_styles(data: dict, result: ValidationResult) -> dict:
	clean = {}
	for status, style in (data or {}).items():
		color = normalize_hex((style or {}).get("color"))
		kind = (style or {}).get("style", "soft").lower()
		if not color:
			result.errors.append(f"status style for {status}: invalid colour")
			continue
		if kind not in BADGE_STYLES:
			result.errors.append(f"status style for {status}: style must be soft, solid or outline")
			continue
		clean[status] = {"color": color, "style": kind}
	return clean


def validate_labels(data: dict, result: ValidationResult) -> dict:
	clean = {}
	for src, dst in (data or {}).items():
		if not isinstance(src, str) or not isinstance(dst, str) or not dst.strip() or len(dst) > 80:
			result.errors.append(f"label override for {src!r} is invalid")
			continue
		if "<" in dst or ">" in dst:
			result.errors.append(f"label override for {src!r} must be plain text")
			continue
		clean[src.strip()] = dst.strip()
	return clean


def validate_hidden(data: dict, result: ValidationResult) -> dict:
	clean = {"menu": [], "field": [], "action": []}
	for kind in clean:
		for target in (data or {}).get(kind, []) or []:
			if kind == "menu" and target not in MENU_KEYS:
				result.errors.append(f"unknown menu key {target!r}")
				continue
			if not isinstance(target, str) or not re.match(r"^[A-Za-z0-9_.\- ]{1,140}$", target):
				result.errors.append(f"invalid {kind} target {target!r}")
				continue
			clean[kind].append(target)
	return clean


def validate_layer(layer: dict, uploaded_fonts: tuple[str, ...] = ()) -> tuple[dict, ValidationResult]:
	"""Validate one preset layer. Unknown top-level keys and free-form CSS are rejected."""
	result = ValidationResult()
	allowed = {
		"tokens",
		"typography",
		"shape",
		"layout",
		"widgets",
		"labels",
		"hidden",
		"status_styles",
		"branding",
	}
	clean: dict = {}
	for key in layer or {}:
		if key not in allowed:
			result.errors.append(f"'{key}' is not a configurable setting")
	if "tokens" in layer:
		clean["tokens"] = validate_colors(layer["tokens"], result)
	if "typography" in layer:
		clean["typography"] = validate_typography(layer["typography"], result, uploaded_fonts)
	if "shape" in layer:
		clean["shape"] = validate_shape(layer["shape"], result)
	if "layout" in layer:
		clean["layout"] = validate_layout(layer["layout"], result)
	if layer.get("widgets"):
		clean["widgets"] = validate_widgets(layer["widgets"], result)
	if "labels" in layer:
		clean["labels"] = validate_labels(layer["labels"], result)
	if "hidden" in layer:
		clean["hidden"] = validate_hidden(layer["hidden"], result)
	if "status_styles" in layer:
		clean["status_styles"] = validate_status_styles(layer["status_styles"], result)
	if "branding" in layer:
		clean["branding"] = {
			k: v
			for k, v in (layer["branding"] or {}).items()
			if k in load_defaults()["branding"] and (v is None or isinstance(v, str))
		}
	# contrast is checked on the effective palette (defaults + this layer)
	effective = deep_merge(load_defaults()["tokens"], clean.get("tokens") or {})
	check_contrast(effective, result)
	return clean, result


# ------------------------------------------------------------------ merging
def deep_merge(base: dict, override: dict) -> dict:
	out = copy.deepcopy(base)
	for key, value in (override or {}).items():
		if isinstance(value, dict) and isinstance(out.get(key), dict):
			out[key] = deep_merge(out[key], value)
		elif value is not None:
			out[key] = copy.deepcopy(value)
	return out


def merge_layers(layers: list[dict], defaults: dict | None = None) -> dict:
	"""Global -> Branch -> Role(s) -> user. Lists (widgets) are replaced, hidden lists are unioned."""
	result = copy.deepcopy(defaults or load_defaults())
	for layer in layers:
		if not layer:
			continue
		hidden = layer.get("hidden")
		result = deep_merge(result, {k: v for k, v in layer.items() if k != "hidden"})
		if hidden:
			for kind, items in hidden.items():
				merged = list(dict.fromkeys([*(result["hidden"].get(kind) or []), *items]))
				result["hidden"][kind] = merged
	return result


def resolve_for_roles(config: dict, roles: list[str] | tuple[str, ...]) -> dict:
	"""Filter role-scoped widgets and compute landing page for the user."""
	role_set = set(roles)
	out = copy.deepcopy(config)
	seen: set[str] = set()
	widgets = []
	# Role-specific rows win over generic rows for the same widget.
	ordered = sorted(
		config.get("widgets", []), key=lambda w: (0 if w.get("roles") else 1, w.get("position", 0))
	)
	for w in ordered:
		if w["widget"] in seen or (w.get("roles") and not role_set & set(w["roles"])):
			continue
		seen.add(w["widget"])
		if w.get("enabled", True):
			widgets.append(w)
	out["widgets"] = sorted(widgets, key=lambda w: w.get("position", 0))
	landing = "/"
	for role, route in (config.get("layout", {}).get("landing") or {}).items():
		if role in role_set:
			landing = route
			if role != "Clinic Admin":
				break
	out["layout"]["landing_route"] = landing
	return out


def derive(config: dict) -> dict:
	"""Add derived tokens (readable text on brand colours, font stacks) for the client."""
	out = copy.deepcopy(config)
	for mode in MODES:
		palette = out["tokens"][mode]
		for key in ("primary", "accent", "danger", "success", "warning", "info", "secondary"):
			palette[f"on_{key}"] = on_color(palette[key])
	typo = out["typography"]
	typo["heading_stack"] = FONT_STACKS.get(
		typo.get("heading_font"), f"'{typo.get('heading_font')}', {FONT_STACKS['system']}"
	)
	typo["body_stack"] = FONT_STACKS.get(
		typo.get("body_font"), f"'{typo.get('body_font')}', {FONT_STACKS['system']}"
	)
	return out


def css_variables(config: dict, mode: str = "light") -> dict[str, str]:
	"""Same mapping as frontend/src/theme/engine.ts; used by the print header and tests."""
	palette = config["tokens"][mode]
	out = {f"--c-{k.replace('_', '-')}": to_channels(v) for k, v in palette.items() if normalize_hex(v)}
	typo, shape = config["typography"], config["shape"]
	out["--font-heading"] = typo.get("heading_stack") or FONT_STACKS["system"]
	out["--font-body"] = typo.get("body_stack") or FONT_STACKS["system"]
	out["--text-base"] = f"{typo['base_size']}px"
	out["--type-scale"] = str(typo["scale"])
	out["--radius"] = f"{shape['radius']}px"
	out["--border-width"] = f"{shape['border_width']}px"
	return out


def load_defaults_layer() -> dict:
	"""The bundled defaults expressed as a preset layer (used for reset-to-defaults)."""
	d = load_defaults()
	return {
		k: d[k]
		for k in (
			"tokens",
			"typography",
			"shape",
			"layout",
			"widgets",
			"labels",
			"hidden",
			"status_styles",
			"branding",
		)
	}
