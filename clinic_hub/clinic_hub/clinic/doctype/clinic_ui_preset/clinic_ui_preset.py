# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from clinic_hub.services import ui_config


class ClinicUIPreset(Document):
	def validate(self):
		if self.scope != "Branch":
			self.branch = None
		if self.scope != "Role":
			self.role = None
		ui_config.validate_preset(self)
		if self.is_new():
			self.created_by = frappe.session.user
		self.version_number = cint(self.version_number) + 1

	def on_update(self):
		ui_config.snapshot(self)
		ui_config.enforce_single_active(self)
		ui_config.invalidate(self.name, self.version_number)

	def on_trash(self):
		if self.is_active and self.scope == "Global":
			frappe.throw(_("Activate another global preset before deleting the active one"))
		frappe.db.delete("Clinic UI Preset Version", {"preset": self.name})
		if frappe.db.get_single_value("Clinic UI Settings", "active_preset") == self.name:
			frappe.db.set_single_value("Clinic UI Settings", "active_preset", None)
		ui_config.invalidate(self.name, None)
