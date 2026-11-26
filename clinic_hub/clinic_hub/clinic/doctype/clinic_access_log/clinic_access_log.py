# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document


class ClinicAccessLog(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(_("Access log entries are immutable"))

	def on_trash(self):
		if "System Manager" not in frappe.get_roles():
			frappe.throw(_("Access log entries cannot be deleted"))
