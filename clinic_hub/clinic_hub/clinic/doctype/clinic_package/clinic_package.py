# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from clinic_hub.services import item_sync


class ClinicPackage(Document):
	def validate(self):
		if flt(self.price) < 0:
			frappe.throw(_("Price cannot be negative"))
		seen = set()
		for row in self.items:
			if row.service in seen:
				frappe.throw(_("Service {0} is listed twice").format(row.service))
			seen.add(row.service)
			if (row.qty or 0) <= 0:
				frappe.throw(_("Row {0}: quantity must be positive").format(row.idx))

	def on_update(self):
		item = item_sync.upsert_item(
			existing=self.item,
			code_hint=f"PKG-{self.package_name}",
			item_name=f"Package: {self.package_name}",
			income_account=frappe.db.get_single_value("Clinic Settings", "default_income_account"),
			disabled=not self.is_active,
			source_doctype=self.doctype,
			source_name=self.name,
		)
		if item != self.item:
			self.db_set("item", item, update_modified=False)
		item_sync.upsert_item_price(item, self.price)
