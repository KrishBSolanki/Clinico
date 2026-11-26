from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt

from clinic_hub.api import clean_limit, clean_link, date_range, require_roles
from clinic_hub.constants import ROLE_ACCOUNTANT, ROLE_RECEPTIONIST
from clinic_hub.services import billing, payouts

INVOICE_FIELDS = [
	"name",
	"customer",
	"customer_name",
	"clinic_patient",
	"clinic_appointment",
	"posting_date",
	"grand_total",
	"outstanding_amount",
	"status",
	"docstatus",
	"is_return",
	"currency",
]


def _invoice(name: str) -> dict:
	row = frappe.db.get_value("Sales Invoice", name, INVOICE_FIELDS, as_dict=True)
	if not row or (not row.clinic_patient and not row.clinic_appointment):
		frappe.throw(_("Not a clinic invoice"), frappe.PermissionError)
	return row


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_RECEPTIONIST, ROLE_ACCOUNTANT)
def create_invoice(appointment: str) -> dict | None:
	appointment = clean_link("Clinic Appointment", appointment)
	frappe.get_doc("Clinic Appointment", appointment).check_permission("read")
	name = billing.create_invoice_for_appointment(appointment)
	return _invoice(name) if name else None


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_RECEPTIONIST, ROLE_ACCOUNTANT)
def collect_payment(
	invoice: str, amount: float, mode_of_payment: str | None = None, reference_no: str | None = None
) -> dict:
	invoice = clean_link("Sales Invoice", invoice)
	_invoice(invoice)
	if mode_of_payment:
		clean_link("Mode of Payment", mode_of_payment)
	if flt(amount) <= 0:
		frappe.throw(_("Amount must be positive"))
	pe = billing.collect_payment(invoice, flt(amount), mode_of_payment, (reference_no or "")[:140] or None)
	return {"payment_entry": pe, "invoice": _invoice(invoice)}


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_RECEPTIONIST, ROLE_ACCOUNTANT)
def payment_request(invoice: str) -> dict:
	invoice = clean_link("Sales Invoice", invoice)
	row = _invoice(invoice)
	email = frappe.db.get_value("Clinic Patient", row.clinic_patient, "email") if row.clinic_patient else None
	return {"payment_request": billing.create_payment_request(invoice, email)}


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_RECEPTIONIST, ROLE_ACCOUNTANT)
def list_invoices(
	from_date: str | None = None,
	to_date: str | None = None,
	patient: str | None = None,
	outstanding_only: int = 0,
	limit: int | None = None,
) -> list[dict]:
	filters: list = [["docstatus", "<", 2], ["clinic_patient", "is", "set"]]
	if from_date:
		f, t = date_range(from_date, to_date, max_days=366)
		filters.append(["posting_date", "between", [f, t]])
	if patient:
		filters.append(["clinic_patient", "=", clean_link("Clinic Patient", patient)])
	if int(outstanding_only or 0):
		filters.append(["outstanding_amount", ">", 0])
	return frappe.get_all(
		"Sales Invoice",
		filters=filters,
		fields=INVOICE_FIELDS,
		order_by="posting_date desc",
		limit_page_length=clean_limit(limit, 100, 1000),
	)


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_RECEPTIONIST, ROLE_ACCOUNTANT)
def modes_of_payment() -> list[str]:
	return frappe.get_all("Mode of Payment", filters={"enabled": 1}, pluck="name")


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ACCOUNTANT)
def calculate_payouts(to_date: str | None = None) -> list[str]:
	return payouts.calculate_payouts(to_date)


@frappe.whitelist(methods=["POST"])
@require_roles(ROLE_ACCOUNTANT)
def post_payout(name: str) -> dict:
	name = clean_link("Clinic Payout Entry", name)
	return {"posted": payouts.post_payout(name)}


@frappe.whitelist(methods=["GET"])
@require_roles(ROLE_ACCOUNTANT)
def list_payouts(limit: int | None = None) -> list[dict]:
	return frappe.get_list(
		"Clinic Payout Entry",
		fields=[
			"name",
			"practitioner",
			"from_date",
			"to_date",
			"total_amount",
			"status",
			"posted_doctype",
			"posted_name",
		],
		order_by="creation desc",
		limit_page_length=clean_limit(limit, 50, 500),
	)
