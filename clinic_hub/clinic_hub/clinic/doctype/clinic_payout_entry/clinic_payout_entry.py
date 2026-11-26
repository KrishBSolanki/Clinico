# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

from frappe.model.document import Document
from frappe.utils import flt


class ClinicPayoutEntry(Document):
	def validate(self):
		self.total_amount = sum(flt(i.payout_amount) for i in self.items)
