# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

from frappe.model.document import Document

from clinic_hub.utils.common import require_feature


class ClinicLabOrder(Document):
	def validate(self):
		if self.is_new():
			require_feature("enable_lab", "Lab")
