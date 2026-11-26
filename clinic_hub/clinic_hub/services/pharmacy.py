"""Dispensing through ERPNext stock documents only (rule 7), batch expiry and stock alerts."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import add_days, flt, nowdate

from clinic_hub.constants import ROLE_PHARMACIST
from clinic_hub.exceptions import ExpiredBatchError
from clinic_hub.services import rules
from clinic_hub.utils.common import settings


def validate_items(doc) -> None:
	for row in doc.items:
		if flt(row.qty) <= 0:
			frappe.throw(_("Row {0}: quantity must be positive").format(row.idx))
		has_batch = frappe.db.get_value("Item", row.item_code, "has_batch_no")
		if has_batch and not row.batch_no:
			frappe.throw(_("Row {0}: select a batch for {1}").format(row.idx, row.item_code))
		if row.batch_no:
			batch = frappe.db.get_value(
				"Batch", row.batch_no, ["item", "expiry_date", "disabled"], as_dict=True
			)
			if not batch or batch.item != row.item_code:
				frappe.throw(
					_("Row {0}: batch {1} does not belong to {2}").format(
						row.idx, row.batch_no, row.item_code
					)
				)
			row.expiry_date = batch.expiry_date
			if batch.disabled or rules.batch_is_expired(batch.expiry_date, doc.posting_date or nowdate()):
				frappe.throw(
					_("Row {0}: batch {1} is expired and cannot be dispensed").format(row.idx, row.batch_no),
					ExpiredBatchError,
				)


def dispense(name: str) -> str:
	doc = frappe.get_doc("Clinic Dispense", name, for_update=True)
	doc.check_permission("write")
	if doc.status == "Dispensed":
		return doc.delivery_note or doc.stock_entry
	validate_items(doc)
	company = doc.company or settings().default_company
	if doc.dispense_mode == "Stock Entry":
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Issue",
				"purpose": "Material Issue",
				"company": company,
				"posting_date": doc.posting_date,
				"clinic_dispense": doc.name,
				"items": [
					{
						"item_code": r.item_code,
						"qty": r.qty,
						"s_warehouse": doc.warehouse,
						"batch_no": r.batch_no,
						"use_serial_batch_fields": 1 if r.batch_no else 0,
					}
					for r in doc.items
				],
			}
		)
		se.insert(ignore_permissions=True)
		se.submit()
		doc.db_set({"stock_entry": se.name, "status": "Dispensed"})
		ref = se.name
	else:
		customer = frappe.db.get_value("Clinic Patient", doc.patient, "customer")
		if not customer:
			from clinic_hub.services.patient_sync import ensure_customer

			customer = ensure_customer(frappe.get_doc("Clinic Patient", doc.patient))
		dn = frappe.get_doc(
			{
				"doctype": "Delivery Note",
				"customer": customer,
				"company": company,
				"posting_date": doc.posting_date,
				"set_warehouse": doc.warehouse,
				"clinic_dispense": doc.name,
				"items": [
					{
						"item_code": r.item_code,
						"qty": r.qty,
						"rate": r.rate,
						"warehouse": doc.warehouse,
						"batch_no": r.batch_no,
						"use_serial_batch_fields": 1 if r.batch_no else 0,
					}
					for r in doc.items
				],
			}
		)
		dn.set_missing_values()
		dn.insert(ignore_permissions=True)
		dn.submit()
		doc.db_set({"delivery_note": dn.name, "status": "Dispensed"})
		ref = dn.name
	_update_prescriptions(doc)
	return ref


def _update_prescriptions(doc) -> None:
	if not doc.encounter:
		return
	for row in doc.items:
		if row.prescription_row:
			current = flt(
				frappe.db.get_value("Clinic Prescription Item", row.prescription_row, "dispensed_qty")
			)
			frappe.db.set_value(
				"Clinic Prescription Item",
				row.prescription_row,
				"dispensed_qty",
				current + flt(row.qty),
				update_modified=False,
			)


def low_stock(warehouse: str | None = None, threshold: float | None = None) -> list[dict]:
	s = settings()
	warehouse = warehouse or s.default_warehouse
	threshold = flt(threshold if threshold is not None else s.low_stock_threshold or 10)
	bin_ = DocType("Bin")
	q = (
		frappe.qb.from_(bin_)
		.select(bin_.item_code, bin_.warehouse, bin_.actual_qty)
		.where(bin_.actual_qty < threshold)
	)
	if warehouse:
		q = q.where(bin_.warehouse == warehouse)
	return q.orderby(bin_.actual_qty).limit(200).run(as_dict=True)


def near_expiry(days: int | None = None) -> list[dict]:
	days = int(days if days is not None else settings().near_expiry_days or 30)
	batch = DocType("Batch")
	return (
		frappe.qb.from_(batch)
		.select(batch.name, batch.item, batch.expiry_date, batch.batch_qty)
		.where(
			(batch.expiry_date.between(nowdate(), add_days(nowdate(), days)))
			& (batch.batch_qty > 0)
			& (batch.disabled == 0)
		)
		.orderby(batch.expiry_date)
		.limit(200)
	).run(as_dict=True)


def stock_alerts() -> None:
	if not frappe.db.get_single_value("Clinic Settings", "enable_pharmacy"):
		return
	low, expiring = low_stock(), near_expiry()
	if not (low or expiring):
		return
	users = frappe.get_all(
		"Has Role", filters={"role": ROLE_PHARMACIST, "parenttype": "User"}, pluck="parent"
	)
	for user in set(users):
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": user,
				"type": "Alert",
				"subject": _("{0} items low on stock, {1} batches expiring soon").format(
					len(low), len(expiring)
				),
				"document_type": "Clinic Settings",
				"document_name": "Clinic Settings",
			}
		).insert(ignore_permissions=True)
