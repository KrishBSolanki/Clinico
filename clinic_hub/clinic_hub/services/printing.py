"""Print helpers: the SPA reuses Frappe Print Formats so paper output stays consistent."""

from __future__ import annotations

import frappe
from frappe import _

PRINT_FORMATS = {
	"prescription": ("Clinic Encounter", "Clinic Prescription"),
	"certificate": ("Clinic Encounter", "Clinic Medical Certificate"),
	"summary": ("Clinic Encounter", "Clinic Visit Summary"),
	"lab_report": ("Clinic Lab Result", "Clinic Lab Report"),
	"invoice": ("Sales Invoice", None),
}


def print_header_image() -> str | None:
	"""Jinja helper used by the clinic print formats."""
	from clinic_hub.services.ui_config import active_branding

	return active_branding().get("print_header_image")


def clinic_name() -> str:
	from clinic_hub.services.ui_config import active_branding

	return active_branding().get("clinic_name") or "Clinic"


def render_pdf(kind: str, name: str) -> tuple[str, bytes]:
	if kind not in PRINT_FORMATS:
		frappe.throw(_("Unknown document type"))
	doctype, print_format = PRINT_FORMATS[kind]
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("print")
	if doctype == "Clinic Lab Result" and doc.status != "Verified":
		frappe.throw(_("Only verified results can be printed"))
	if doctype == "Clinic Encounter":
		from clinic_hub.services.timeline import log_access

		log_access(doc.patient, f"Print {kind}", doctype, name)
	html = frappe.get_print(doctype, name, print_format=print_format, doc=doc)
	from frappe.utils.pdf import get_pdf

	return f"{name}-{kind}.pdf", get_pdf(html)


def print_url(kind: str, name: str) -> str:
	doctype, print_format = PRINT_FORMATS[kind]
	from urllib.parse import urlencode

	params = {"doctype": doctype, "name": name, "trigger_print": 1}
	if print_format:
		params["format"] = print_format
	return "/printview?" + urlencode(params)
