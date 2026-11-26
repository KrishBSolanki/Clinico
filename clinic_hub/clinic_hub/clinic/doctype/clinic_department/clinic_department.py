# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document


class ClinicDepartment(Document):
	def validate(self):
		if self.company:
			for field in ("income_account", "cost_center"):
				value = self.get(field)
				doctype = "Account" if field == "income_account" else "Cost Center"
				if value and frappe.db.get_value(doctype, value, "company") != self.company:
					frappe.throw(_("{0} does not belong to {1}").format(value, self.company))
