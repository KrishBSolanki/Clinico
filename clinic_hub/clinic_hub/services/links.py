"""doc_events on ERPNext documents (rule 6): keep clinic links accurate when the
documents they point to are cancelled, amended or deleted."""

from __future__ import annotations

import frappe
from frappe.utils import now_datetime

from clinic_hub.services.billing import refresh_invoice_links


def _flag(doctype: str, name: str, message: str) -> None:
	current = frappe.db.get_value(doctype, name, "link_flags") or ""
	line = f"{now_datetime():%Y-%m-%d %H:%M} {message}"
	frappe.db.set_value(
		doctype, name, "link_flags", (current + "\n" + line).strip()[-2000:], update_modified=False
	)


def on_sales_invoice_change(doc, method=None) -> None:
	appointment = doc.get("clinic_appointment")
	if doc.is_return:
		if appointment and method == "on_cancel":
			frappe.db.set_value("Clinic Appointment", appointment, "credit_note", None, update_modified=False)
			_flag("Clinic Appointment", appointment, f"Credit note {doc.name} cancelled")
		return
	if method == "on_cancel":
		for appt in frappe.get_all("Clinic Appointment", filters={"sales_invoice": doc.name}, pluck="name"):
			# Clear the link so a corrected (amended) invoice can be linked or regenerated.
			frappe.db.set_value(
				"Clinic Appointment",
				appt,
				{"sales_invoice": None, "invoice_status": "Cancelled", "outstanding_amount": 0},
				update_modified=False,
			)
			_flag("Clinic Appointment", appt, f"Sales Invoice {doc.name} cancelled")
		for order in frappe.get_all("Clinic Lab Order", filters={"sales_invoice": doc.name}, pluck="name"):
			frappe.db.set_value("Clinic Lab Order", order, "sales_invoice", None, update_modified=False)
		for usage in frappe.get_all(
			"Clinic Package Usage", filters={"sales_invoice": doc.name}, pluck="name"
		):
			frappe.db.set_value("Clinic Package Usage", usage, "sales_invoice", None, update_modified=False)
		return
	if appointment and method == "on_submit":
		current = frappe.db.get_value("Clinic Appointment", appointment, "sales_invoice")
		if not current or frappe.db.get_value("Sales Invoice", current, "docstatus") == 2:
			# Amended invoice (amended_from) inherits clinic_appointment and takes over the link.
			frappe.db.set_value(
				"Clinic Appointment", appointment, "sales_invoice", doc.name, update_modified=False
			)
	refresh_invoice_links(doc.name)


def on_sales_invoice_trash(doc, method=None) -> None:
	for appt in frappe.get_all("Clinic Appointment", filters={"sales_invoice": doc.name}, pluck="name"):
		frappe.db.set_value(
			"Clinic Appointment",
			appt,
			{"sales_invoice": None, "invoice_status": None, "outstanding_amount": 0},
			update_modified=False,
		)


def on_payment_entry_change(doc, method=None) -> None:
	for ref in doc.get("references") or []:
		if ref.reference_doctype == "Sales Invoice":
			refresh_invoice_links(ref.reference_name)


def on_stock_document_cancel(doc, method=None) -> None:
	dispense = doc.get("clinic_dispense")
	if not dispense or not frappe.db.exists("Clinic Dispense", dispense):
		return
	field = "delivery_note" if doc.doctype == "Delivery Note" else "stock_entry"
	frappe.db.set_value(
		"Clinic Dispense", dispense, {field: None, "status": "Cancelled"}, update_modified=False
	)
	_flag("Clinic Dispense", dispense, f"{doc.doctype} {doc.name} cancelled")


def on_payout_document_cancel(doc, method=None) -> None:
	payout = frappe.db.get_value(
		"Clinic Payout Entry", {"posted_doctype": doc.doctype, "posted_name": doc.name}, "name"
	)
	if payout:
		frappe.db.set_value(
			"Clinic Payout Entry",
			payout,
			{"posted_doctype": None, "posted_name": None, "status": "Calculated"},
			update_modified=False,
		)
		_flag("Clinic Payout Entry", payout, f"{doc.doctype} {doc.name} cancelled")


def on_event_trash(doc, method=None) -> None:
	if frappe.flags.clinic_event_cleanup:
		return
	if doc.get("reference_doctype") == "Clinic Appointment" and doc.get("reference_docname"):
		frappe.db.set_value("Clinic Appointment", doc.reference_docname, "event", None, update_modified=False)
