"""Prepaid service packages: balances, consumption under lock, expiry."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days, cint, getdate, now_datetime, nowdate

from clinic_hub.exceptions import PackageUnavailableError
from clinic_hub.services import rules


def init_usage(doc) -> None:
	"""before_insert of Clinic Package Usage: balances and validity from the package."""
	pkg = frappe.get_doc("Clinic Package", doc.package)
	if not pkg.is_active:
		frappe.throw(_("Package {0} is not active").format(pkg.name), PackageUnavailableError)
	doc.valid_till = doc.valid_till or add_days(doc.purchase_date or nowdate(), cint(pkg.valid_days) or 365)
	if not doc.balances:
		for row in pkg.items:
			doc.append(
				"balances",
				{"service": row.service, "total_qty": row.qty, "used_qty": 0, "remaining_qty": row.qty},
			)


def covers(usage: str, service: str) -> bool:
	row = frappe.db.get_value("Clinic Package Usage", usage, ["status", "valid_till"], as_dict=True)
	if not row:
		return False
	remaining = frappe.db.get_value(
		"Clinic Package Balance",
		{"parent": usage, "parenttype": "Clinic Package Usage", "service": service},
		"remaining_qty",
	)
	return rules.package_can_consume(row.status, row.valid_till, nowdate(), cint(remaining))[0]


def consume(usage_name: str, service: str, appointment: str | None = None, qty: int = 1) -> None:
	usage = frappe.get_doc("Clinic Package Usage", usage_name, for_update=True)
	if appointment and any(
		log.appointment == appointment and log.service == service for log in usage.usage_log
	):
		return  # idempotent per appointment
	row = next((b for b in usage.balances if b.service == service), None)
	ok, reason = rules.package_can_consume(
		usage.status, usage.valid_till, nowdate(), cint(row.remaining_qty) if row else 0, qty
	)
	if not ok:
		frappe.throw(_(reason), PackageUnavailableError)
	row.used_qty = cint(row.used_qty) + qty
	row.remaining_qty = cint(row.total_qty) - row.used_qty
	usage.append(
		"usage_log", {"appointment": appointment, "service": service, "qty": qty, "used_on": now_datetime()}
	)
	if all(cint(b.remaining_qty) <= 0 for b in usage.balances):
		usage.status = "Exhausted"
	usage.flags.ignore_permissions = True
	usage.save()


def consume_for_appointment(appt) -> None:
	if appt.package_usage and appt.service:
		consume(appt.package_usage, appt.service, appt.name)


def validate_for_booking(usage: str, service: str | None, patient: str) -> None:
	row = frappe.db.get_value(
		"Clinic Package Usage", usage, ["patient", "status", "valid_till"], as_dict=True
	)
	if not row or row.patient != patient:
		frappe.throw(_("Package {0} does not belong to this patient").format(usage), PackageUnavailableError)
	if service and not covers(usage, service):
		frappe.throw(_("Package {0} cannot be used for {1}").format(usage, service), PackageUnavailableError)


def expire_packages() -> None:
	for name in frappe.get_all(
		"Clinic Package Usage", filters={"status": "Active", "valid_till": ("<", nowdate())}, pluck="name"
	):
		frappe.db.set_value("Clinic Package Usage", name, "status", "Expired")


def bill_usage(usage_name: str) -> str | None:
	from clinic_hub.services.billing import add_line, finalize, new_invoice

	row = frappe.db.get_value(
		"Clinic Package Usage",
		usage_name,
		["sales_invoice", "patient", "package"],
		as_dict=True,
		for_update=True,
	)
	if row.sales_invoice and frappe.db.get_value("Sales Invoice", row.sales_invoice, "docstatus") in (0, 1):
		return row.sales_invoice
	item = frappe.db.get_value("Clinic Package", row.package, "item")
	if not item:
		return None
	si = new_invoice(patient=row.patient, company=None, branch=None, department=None)
	si.clinic_package_usage = usage_name
	add_line(si, item_code=item)
	si.set_missing_values()
	si.calculate_taxes_and_totals()
	name = finalize(si)
	frappe.db.set_value("Clinic Package Usage", usage_name, "sales_invoice", name, update_modified=False)
	return name
