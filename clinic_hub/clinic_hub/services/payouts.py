"""Practitioner payouts: nightly calculation into Clinic Payout Entry, then posting to
Purchase Invoice (visiting) or Additional Salary / Journal Entry (employees)."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.query_builder.functions import Sum
from frappe.utils import add_days, flt, nowdate

from clinic_hub.services import rules
from clinic_hub.utils.common import log_error, settings


def _eligible(to_date) -> list[dict]:
	appt = DocType("Clinic Appointment")
	si = DocType("Sales Invoice")
	return (
		frappe.qb.from_(appt)
		.join(si)
		.on(si.name == appt.sales_invoice)
		.select(
			appt.name,
			appt.practitioner,
			appt.service,
			appt.appointment_date,
			si.name.as_("invoice"),
			si.net_total,
		)
		.where(
			(appt.status == "Completed")
			& (appt.payout_entry.isnull() | (appt.payout_entry == ""))
			& (si.docstatus == 1)
			& (appt.appointment_date <= to_date)
		)
	).run(as_dict=True)


def calculate_payouts(to_date=None) -> list[str]:
	to_date = to_date or add_days(nowdate(), -1)
	by_practitioner: dict[str, list[dict]] = {}
	for row in _eligible(to_date):
		by_practitioner.setdefault(row.practitioner, []).append(row)
	created = []
	for practitioner, rows in by_practitioner.items():
		try:
			created.append(_create_entry(practitioner, rows))
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			log_error("payout calculation failed", practitioner=practitioner)
	return [c for c in created if c]


def _create_entry(practitioner: str, rows: list[dict]) -> str | None:
	prac = frappe.get_doc("Clinic Practitioner", practitioner)
	rule_rows = [r.as_dict() for r in prac.payout_rules]
	entry = frappe.new_doc("Clinic Payout Entry")
	entry.practitioner = practitioner
	entry.company = prac.company or settings().default_company
	entry.from_date = min(r.appointment_date for r in rows)
	entry.to_date = max(r.appointment_date for r in rows)
	for r in rows:
		rule = rules.pick_payout_rule(rule_rows, r.service)
		amount = rules.payout_amount(rule, flt(r.net_total))
		if amount <= 0:
			continue
		entry.append(
			"items",
			{
				"appointment": r.name,
				"service": r.service,
				"sales_invoice": r.invoice,
				"invoice_amount": flt(r.net_total),
				"payout_type": rule.get("payout_type") if rule else None,
				"payout_value": flt(rule.get("value")) if rule else 0,
				"payout_amount": amount,
			},
		)
	if not entry.items:
		return None
	entry.insert(ignore_permissions=True)
	for item in entry.items:
		frappe.db.set_value(
			"Clinic Appointment", item.appointment, "payout_entry", entry.name, update_modified=False
		)
	return entry.name


def calculate_nightly_payouts() -> None:
	calculate_payouts()


def post_payout(name: str) -> str:
	entry = frappe.get_doc("Clinic Payout Entry", name, for_update=True)
	if entry.posted_name:
		return entry.posted_name
	s = settings()
	prac = frappe.get_doc("Clinic Practitioner", entry.practitioner)
	if prac.practitioner_type == "Visiting":
		if not prac.supplier or not s.payout_item:
			frappe.throw(_("Set the supplier on the practitioner and the payout item in Clinic Settings"))
		pi = frappe.get_doc(
			{
				"doctype": "Purchase Invoice",
				"supplier": prac.supplier,
				"company": entry.company,
				"posting_date": nowdate(),
				"clinic_payout_entry": entry.name,
				"items": [
					{
						"item_code": s.payout_item,
						"qty": 1,
						"rate": entry.total_amount,
						"expense_account": s.payout_expense_account,
					}
				],
			}
		)
		pi.insert(ignore_permissions=True)
		doctype, docname = "Purchase Invoice", pi.name
	elif (
		frappe.db.exists("DocType", "Additional Salary")
		and s.get("payout_salary_component")
		and prac.employee
	):
		add = frappe.get_doc(
			{
				"doctype": "Additional Salary",
				"employee": prac.employee,
				"company": entry.company,
				"salary_component": s.payout_salary_component,
				"amount": entry.total_amount,
				"payroll_date": nowdate(),
				"overwrite_salary_structure_amount": 0,
			}
		)
		add.insert(ignore_permissions=True)
		doctype, docname = "Additional Salary", add.name
	else:
		if not (s.payout_expense_account and s.payout_payable_account and prac.employee):
			frappe.throw(
				_("Set payout expense and payable accounts in Clinic Settings and link the Employee")
			)
		je = frappe.get_doc(
			{
				"doctype": "Journal Entry",
				"voucher_type": "Journal Entry",
				"company": entry.company,
				"posting_date": nowdate(),
				"clinic_payout_entry": entry.name,
				"user_remark": f"Practitioner payout {entry.name}",
				"accounts": [
					{"account": s.payout_expense_account, "debit_in_account_currency": entry.total_amount},
					{
						"account": s.payout_payable_account,
						"credit_in_account_currency": entry.total_amount,
						"party_type": "Employee",
						"party": prac.employee,
					},
				],
			}
		)
		je.insert(ignore_permissions=True)
		doctype, docname = "Journal Entry", je.name
	entry.db_set({"posted_doctype": doctype, "posted_name": docname, "status": "Posted"})
	return docname


def payout_summary(from_date, to_date) -> list[dict]:
	pe = DocType("Clinic Payout Entry")
	return (
		frappe.qb.from_(pe)
		.select(pe.practitioner, pe.status, Sum(pe.total_amount).as_("amount"))
		.where((pe.from_date >= from_date) & (pe.to_date <= to_date))
		.groupby(pe.practitioner, pe.status)
	).run(as_dict=True)
