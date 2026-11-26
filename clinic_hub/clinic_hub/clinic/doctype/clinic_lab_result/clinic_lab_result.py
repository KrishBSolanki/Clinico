# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

from clinic_hub.services import lab


class ClinicLabResult(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if (
			before
			and before.status == "Verified"
			and self.status == "Verified"
			and not self.flags.ignore_verified_lock
		):
			changed = [(a.parameter, a.value) for a in before.result_items] != [
				(b.parameter, b.value) for b in self.result_items
			]
			if changed:
				frappe.throw(_("Verified results cannot be changed"))
		if self.status != "Verified":
			self.visible_to_patient = 0
		lab.flag_result(self)
