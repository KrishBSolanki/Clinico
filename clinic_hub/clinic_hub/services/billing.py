"""Invoicing through ERPNext (rules 5 and 6).

* Idempotent: the appointment row is locked FOR UPDATE and `sales_invoice` re-checked
  before anything is created; an invoice already carrying `clinic_appointment` is
  re-linked instead of duplicated (this covers a crash between insert and link).
* Pricing comes from ERPNext: Price List + Pricing Rules via set_missing_values().
  Only clinic rules (practitioner fee, follow-up fee) override price_list_rate,
  and any pricing-rule discount is then reapplied on top.
* Payments use Payment Entry; refunds use Credit Note (or cancel, per settings).
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, nowdate

from clinic_hub.utils.common import log, log_error, settings

PENDING = "Pending Retry"
NOT_BILLABLE = "Not Billable"


# ------------------------------------------------------------------ helpers
def _cost_center(branch: str | None, department: str | None) -> str | None:
	if branch:
		cc = frappe.db.get_value("Branch", branch, "clinic_cost_center")
		if cc:
			return cc
	if department:
		cc = frappe.db.get_value("Clinic Department", department, "cost_center")
		if cc:
			return cc
	return settings().default_cost_center


def _income_account(department: str | None) -> str | None:
	if department:
		acc = frappe.db.get_value("Clinic Department", department, "income_account")
		if acc:
			return acc
	return settings().default_income_account


def _customer_for(patient: str) -> str:
	from clinic_hub.services.patient_sync import ensure_customer

	doc = frappe.get_doc("Clinic Patient", patient)
	return ensure_customer(doc)


def _status_values(si_name: str) -> dict:
	si = frappe.db.get_value(
		"Sales Invoice", si_name, ["status", "outstanding_amount", "docstatus"], as_dict=True
	)
	if not si:
		return {"invoice_status": None, "outstanding_amount": 0}
	status = "Draft" if si.docstatus == 0 else si.status
	return {"invoice_status": status, "outstanding_amount": flt(si.outstanding_amount)}


def new_invoice(
	*, patient: str, company: str | None, branch: str | None, department: str | None, posting_date=None
):
	s = settings()
	si = frappe.new_doc("Sales Invoice")
	si.customer = _customer_for(patient)
	si.company = company or s.default_company
	si.posting_date = posting_date or nowdate()
	si.set_posting_time = 1
	si.due_date = si.posting_date
	si.clinic_patient = patient
	if s.default_price_list:
		si.selling_price_list = s.default_price_list
	if s.default_receivable_account:
		si.debit_to = s.default_receivable_account
	si.cost_center = _cost_center(branch, department)
	return si


def add_line(
	si,
	*,
	item_code: str,
	qty: float = 1,
	department: str | None = None,
	branch: str | None = None,
	description: str | None = None,
) -> None:
	si.append(
		"items",
		{
			"item_code": item_code,
			"qty": qty,
			"income_account": _income_account(department),
			"cost_center": _cost_center(branch, department),
			"description": description,
		},
	)


def _override_rate(row, fee: float) -> None:
	"""Clinic fee replaces the list price; any pricing-rule discount still applies."""
	row.price_list_rate = flt(fee)
	disc = flt(row.get("discount_percentage"))
	row.rate = flt(fee) * (1 - disc / 100.0) if disc else flt(fee)


def finalize(si, submit: bool | None = None) -> str:
	si.flags.ignore_permissions = True
	si.insert(ignore_permissions=True)
	if submit if submit is not None else cint(settings().submit_invoice):
		si.submit()
	return si.name


# ------------------------------------------------------------------ appointment invoice
def create_invoice_for_appointment(appointment: str) -> str | None:
	"""Idempotent: returns the existing invoice when present. Must run inside one transaction."""
	row = frappe.db.get_value(
		"Clinic Appointment",
		appointment,
		[
			"name",
			"sales_invoice",
			"patient",
			"practitioner",
			"service",
			"department",
			"branch",
			"company",
			"fee_amount",
			"package_usage",
			"encounter",
			"is_follow_up",
			"status",
		],
		as_dict=True,
		for_update=True,
	)
	if not row:
		frappe.throw(_("Appointment {0} not found").format(appointment))

	if row.sales_invoice and frappe.db.get_value("Sales Invoice", row.sales_invoice, "docstatus") in (0, 1):
		return row.sales_invoice
	existing = frappe.db.get_value(
		"Sales Invoice", {"clinic_appointment": appointment, "docstatus": ("<", 2), "is_return": 0}, "name"
	)
	if existing:
		_link(appointment, existing)
		return existing

	si = new_invoice(patient=row.patient, company=row.company, branch=row.branch, department=row.department)
	si.clinic_appointment = appointment

	covered_by_package = False
	if row.package_usage and row.service:
		from clinic_hub.services.packages import covers

		covered_by_package = covers(row.package_usage, row.service)

	service_item = frappe.db.get_value("Clinic Service", row.service, "item") if row.service else None
	if service_item and not covered_by_package:
		add_line(si, item_code=service_item, department=row.department, branch=row.branch)
	if row.encounter:
		for proc in frappe.get_all(
			"Clinic Encounter Procedure",
			filters={"parent": row.encounter, "parenttype": "Clinic Encounter", "billed": 0},
			fields=["name", "service", "qty"],
		):
			item = frappe.db.get_value("Clinic Service", proc.service, "item")
			if item:
				add_line(si, item_code=item, qty=proc.qty or 1, department=row.department, branch=row.branch)

	if not si.items:
		frappe.db.set_value(
			"Clinic Appointment", appointment, "invoice_status", NOT_BILLABLE, update_modified=False
		)
		return None

	si.set_missing_values()
	if service_item and not covered_by_package and row.fee_amount is not None:
		service_type = frappe.db.get_value("Clinic Service", row.service, "service_type")
		if service_type == "Consultation" and (row.is_follow_up or flt(row.fee_amount)):
			_override_rate(si.items[0], row.fee_amount)
	si.calculate_taxes_and_totals()
	if flt(si.grand_total) <= 0 and len(si.items) == 1 and row.is_follow_up:
		frappe.db.set_value(
			"Clinic Appointment", appointment, "invoice_status", NOT_BILLABLE, update_modified=False
		)
		return None

	name = finalize(si)
	if row.encounter:
		frappe.db.set_value(
			"Clinic Encounter Procedure",
			{"parent": row.encounter, "parenttype": "Clinic Encounter"},
			"billed",
			1,
			update_modified=False,
		)
	_link(appointment, name)
	log("invoice_created", appointment=appointment, invoice=name)
	return name


def _link(appointment: str, invoice: str) -> None:
	frappe.db.set_value(
		"Clinic Appointment",
		appointment,
		{"sales_invoice": invoice, **_status_values(invoice)},
		update_modified=False,
	)


def invoice_appointment_safely(appointment: str) -> None:
	"""Used by status side effects: never blocks the status change. Failures are retried in background."""
	frappe.db.savepoint("clinic_invoice")
	try:
		create_invoice_for_appointment(appointment)
	except Exception:
		frappe.db.rollback(save_point="clinic_invoice")
		frappe.db.set_value(
			"Clinic Appointment", appointment, "invoice_status", PENDING, update_modified=False
		)
		log_error("invoice creation failed", appointment=appointment)
		frappe.enqueue(
			"clinic_hub.services.billing.invoice_job",
			queue="short",
			appointment=appointment,
			enqueue_after_commit=True,
			job_id=f"clinic_invoice::{appointment}",
			deduplicate=True,
		)


def invoice_job(appointment: str) -> None:
	"""Background retry. Safe to run any number of times."""
	create_invoice_for_appointment(appointment)
	frappe.db.commit()


def retry_pending_invoices() -> None:
	since = add_days(nowdate(), -7)
	trigger = settings().invoice_trigger
	filters = [["appointment_date", ">=", since], ["sales_invoice", "is", "not set"]]
	names = set(
		frappe.get_all(
			"Clinic Appointment", filters=[*filters, ["invoice_status", "=", PENDING]], pluck="name"
		)
	)
	if trigger in ("On Completed", "On Checked In"):
		names.update(
			frappe.get_all(
				"Clinic Appointment",
				filters=[*filters, ["status", "=", "Completed"], ["invoice_status", "in", ["", None]]],
				pluck="name",
			)
		)
	for name in names:
		try:
			create_invoice_for_appointment(name)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			log_error("invoice retry failed", appointment=name)


# ------------------------------------------------------------------ fees
def charge_fee(appointment: str, amount: float | None, kind: str) -> str | None:
	"""Late-cancellation or no-show fee as its own invoice (idempotent via cancellation_fee_invoice)."""
	if not flt(amount):
		return None
	s = settings()
	row = frappe.db.get_value(
		"Clinic Appointment",
		appointment,
		["cancellation_fee_invoice", "patient", "company", "branch", "department"],
		as_dict=True,
		for_update=True,
	)
	if row.cancellation_fee_invoice and frappe.db.get_value(
		"Sales Invoice", row.cancellation_fee_invoice, "docstatus"
	) in (0, 1):
		return row.cancellation_fee_invoice
	item = (
		frappe.db.get_value("Clinic Service", s.cancellation_fee_service, "item")
		if s.cancellation_fee_service
		else None
	)
	if not item:
		log_error("fee service not configured", appointment=appointment, kind=kind)
		return None
	si = new_invoice(patient=row.patient, company=row.company, branch=row.branch, department=row.department)
	add_line(
		si,
		item_code=item,
		department=row.department,
		branch=row.branch,
		description=_("Late cancellation fee") if kind == "late_cancel" else _("No-show fee"),
	)
	si.set_missing_values()
	_override_rate(si.items[0], amount)
	si.calculate_taxes_and_totals()
	name = finalize(si)
	frappe.db.set_value(
		"Clinic Appointment", appointment, "cancellation_fee_invoice", name, update_modified=False
	)
	return name


# ------------------------------------------------------------------ cancellation / refunds
def handle_cancellation(appointment: str, late: bool = False) -> None:
	row = frappe.db.get_value(
		"Clinic Appointment", appointment, ["sales_invoice", "credit_note"], as_dict=True, for_update=True
	)
	s = settings()
	if row.sales_invoice:
		docstatus = frappe.db.get_value("Sales Invoice", row.sales_invoice, "docstatus")
		if docstatus == 0:
			frappe.delete_doc("Sales Invoice", row.sales_invoice, ignore_permissions=True, force=True)
			frappe.db.set_value(
				"Clinic Appointment",
				appointment,
				{"sales_invoice": None, "invoice_status": None, "outstanding_amount": 0},
				update_modified=False,
			)
		elif docstatus == 1 and not row.credit_note:
			if s.refund_mode == "Cancel Invoice":
				si = frappe.get_doc("Sales Invoice", row.sales_invoice)
				si.flags.ignore_permissions = True
				si.cancel()
				frappe.db.set_value(
					"Clinic Appointment",
					appointment,
					{"invoice_status": "Cancelled", "outstanding_amount": 0},
					update_modified=False,
				)
			else:
				make_credit_note(appointment, row.sales_invoice)
	if late and flt(s.late_cancellation_fee):
		charge_fee(appointment, s.late_cancellation_fee, "late_cancel")


def make_credit_note(appointment: str, invoice: str) -> str:
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import make_sales_return

	original = frappe.db.get_value(
		"Sales Invoice", invoice, ["grand_total", "outstanding_amount"], as_dict=True
	)
	cn = make_sales_return(invoice)
	cn.clinic_appointment = appointment
	cn.flags.ignore_permissions = True
	cn.insert(ignore_permissions=True)
	cn.submit()
	frappe.db.set_value(
		"Clinic Appointment",
		appointment,
		{"credit_note": cn.name, "invoice_status": "Credit Note Issued"},
		update_modified=False,
	)
	paid = flt(original.grand_total) - flt(original.outstanding_amount)
	if paid > 0:
		try:
			refund_payment(cn.name, paid)
		except Exception:
			frappe.db.set_value(
				"Clinic Appointment", appointment, "invoice_status", "Refund Pending", update_modified=False
			)
			log_error("refund failed", appointment=appointment, invoice=invoice, credit_note=cn.name)
	return cn.name


def refund_payment(credit_note: str, amount: float, mode_of_payment: str | None = None) -> str:
	return collect_payment(
		credit_note, amount, mode_of_payment=mode_of_payment, reference_no=f"Refund {credit_note}"
	)


# ------------------------------------------------------------------ payments
def collect_payment(
	invoice: str, amount: float, mode_of_payment: str | None = None, reference_no: str | None = None
) -> str:
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account

	si = frappe.get_doc("Sales Invoice", invoice)
	if si.docstatus == 0:
		si.flags.ignore_permissions = True
		si.submit()
	amount = abs(flt(amount))
	if amount <= 0 or amount > abs(flt(si.outstanding_amount)) + 0.01:
		frappe.throw(
			_("Amount must be between 0 and the outstanding amount {0}").format(
				abs(flt(si.outstanding_amount))
			)
		)
	mode_of_payment = mode_of_payment or "Cash"
	pe = get_payment_entry("Sales Invoice", invoice, party_amount=amount)
	pe.mode_of_payment = mode_of_payment
	account = (get_bank_cash_account(mode_of_payment, si.company) or {}).get("account")
	if account:
		if pe.payment_type == "Receive":
			pe.paid_to = account
		else:
			pe.paid_from = account
	pe.paid_amount = amount
	pe.received_amount = amount
	if pe.payment_type == "Receive":
		for ref in pe.references:
			ref.allocated_amount = amount
	pe.reference_no = reference_no or invoice
	pe.reference_date = nowdate()
	pe.flags.ignore_permissions = True
	pe.insert(ignore_permissions=True)
	pe.submit()
	return pe.name


def create_payment_request(invoice: str, email: str | None = None) -> str:
	from erpnext.accounts.doctype.payment_request.payment_request import make_payment_request

	pr = make_payment_request(
		dt="Sales Invoice", dn=invoice, recipient_id=email, submit_doc=1, mute_email=1, return_doc=1
	)
	return pr.name


def refresh_invoice_links(invoice: str) -> None:
	for appt in frappe.get_all("Clinic Appointment", filters={"sales_invoice": invoice}, pluck="name"):
		frappe.db.set_value("Clinic Appointment", appt, _status_values(invoice), update_modified=False)
