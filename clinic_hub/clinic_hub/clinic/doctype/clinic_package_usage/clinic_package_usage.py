# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

from clinic_hub.services import packages
from clinic_hub.utils.common import require_feature


class ClinicPackageUsage(Document):
	def before_insert(self):
		require_feature("enable_packages", "Packages")
		packages.init_usage(self)

	def validate(self):
		for row in self.balances:
			if (row.remaining_qty or 0) < 0:
				frappe.throw(_("Balance for {0} cannot be negative").format(row.service))
