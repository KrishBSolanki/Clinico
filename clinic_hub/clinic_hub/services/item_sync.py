"""Sync rule 3: Clinic Service / Clinic Package <-> non-stock Item and Item Price."""

from __future__ import annotations

import frappe
from frappe.utils import flt

from clinic_hub.utils.common import settings


def default_price_list() -> str | None:
	return (
		settings().default_price_list
		or frappe.db.get_single_value("Selling Settings", "selling_price_list")
		or ("Standard Selling" if frappe.db.exists("Price List", "Standard Selling") else None)
	)


def default_item_group() -> str:
	s = settings()
	if s.service_item_group:
		return s.service_item_group
	for name in ("Clinic Services", "Services", "All Item Groups"):
		if frappe.db.exists("Item Group", name):
			return name
	return "All Item Groups"


def upsert_item(
	*,
	existing: str | None,
	code_hint: str,
	item_name: str,
	description: str | None = None,
	income_account: str | None = None,
	disabled: bool = False,
	item_tax_template: str | None = None,
	source_doctype: str,
	source_name: str,
) -> str:
	"""Create or update the Item behind a clinic master. Returns the item code."""
	company = settings().default_company
	if existing and frappe.db.exists("Item", existing):
		item = frappe.get_doc("Item", existing)
	else:
		code = code_hint[:140]
		if frappe.db.exists("Item", code):
			code = f"{code[:130]}-{frappe.generate_hash(length=5).upper()}"
		item = frappe.new_doc("Item")
		item.item_code = code
		item.is_stock_item = 0
		item.is_sales_item = 1
		item.is_purchase_item = 0
		item.include_item_in_manufacturing = 0
		item.stock_uom = "Nos"
		item.item_group = default_item_group()
	item.item_name = item_name[:140]
	item.description = description or item_name
	item.disabled = 1 if disabled else 0

	if company:
		row = next((d for d in item.get("item_defaults") or [] if d.company == company), None)
		if not row:
			row = item.append("item_defaults", {"company": company})
		if income_account:
			row.income_account = income_account
		if not row.default_price_list and default_price_list():
			row.default_price_list = default_price_list()

	if item_tax_template:
		if not any(t.item_tax_template == item_tax_template for t in item.get("taxes") or []):
			item.append("taxes", {"item_tax_template": item_tax_template})

	item.flags.ignore_mandatory = True
	item.flags.clinic_source = (source_doctype, source_name)
	item.save(ignore_permissions=True)
	return item.name


def upsert_item_price(item_code: str, rate: float | None, price_list: str | None = None) -> str | None:
	"""Price changes go to Item Price on the default selling price list (never the Item rate)."""
	price_list = price_list or default_price_list()
	if not price_list or rate is None:
		return None
	name = frappe.db.get_value(
		"Item Price",
		{
			"item_code": item_code,
			"price_list": price_list,
			"customer": ("is", "not set"),
			"uom": ("in", ["Nos", "", None]),
		},
		"name",
	) or frappe.db.get_value("Item Price", {"item_code": item_code, "price_list": price_list}, "name")
	if name:
		if flt(frappe.db.get_value("Item Price", name, "price_list_rate")) != flt(rate):
			doc = frappe.get_doc("Item Price", name)
			doc.price_list_rate = flt(rate)
			doc.save(ignore_permissions=True)
		return name
	doc = frappe.get_doc(
		{
			"doctype": "Item Price",
			"item_code": item_code,
			"price_list": price_list,
			"price_list_rate": flt(rate),
			"uom": "Nos",
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name
