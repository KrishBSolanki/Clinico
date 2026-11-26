# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

from clinic_hub.services import pharmacy
from clinic_hub.utils.common import require_feature


class ClinicDispense(Document):
	def validate(self):
		if self.is_new():
			require_feature("enable_pharmacy", "Pharmacy")
		before = self.get_doc_before_save()
		if before and before.status == "Dispensed" and not self.flags.ignore_dispensed_lock:
			frappe.throw(_("Dispensed records cannot be edited. Cancel the stock document instead."))
		pharmacy.validate_items(self)
