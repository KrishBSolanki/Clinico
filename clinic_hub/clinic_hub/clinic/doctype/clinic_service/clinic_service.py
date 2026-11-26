# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from clinic_hub.exceptions import LinkedRecordsError
from clinic_hub.services import item_sync


class ClinicService(Document):
	def validate(self):
		if cint(self.duration_minutes) <= 0:
			self.duration_minutes = 15
		if flt(self.default_price) < 0:
			frappe.throw(_("Price cannot be negative"))
		if not self.taxable:
			self.item_tax_template = None

	def on_update(self):
		income = (
			frappe.db.get_value("Clinic Department", self.department, "income_account")
			if self.department
			else None
		)
		income = income or frappe.db.get_single_value("Clinic Settings", "default_income_account")
		item = item_sync.upsert_item(
			existing=self.item,
			code_hint=self.service_name,
			item_name=self.service_name,
			description=self.description,
			income_account=income,
			disabled=not self.is_active,
			item_tax_template=self.item_tax_template,
			source_doctype=self.doctype,
			source_name=self.name,
		)
		if item != self.item:
			self.db_set("item", item, update_modified=False)
		before = self.get_doc_before_save()
		if (
			before is None
			or flt(before.default_price) != flt(self.default_price)
			or item != (before.item if before else None)
		):
			item_sync.upsert_item_price(item, self.default_price)

	def on_trash(self):
		if frappe.db.exists("Clinic Appointment", {"service": self.name}):
			frappe.throw(_("Service is used by appointments. Mark it inactive instead."), LinkedRecordsError)
		if self.item and frappe.db.exists("Item", self.item):
			frappe.db.set_value("Item", self.item, "disabled", 1)
