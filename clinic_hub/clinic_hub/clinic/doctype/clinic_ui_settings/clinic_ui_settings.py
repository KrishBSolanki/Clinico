# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

from frappe.model.document import Document

from clinic_hub.services import ui_config


class ClinicUISettings(Document):
	def validate(self):
		if self.maintenance_banner:
			self.maintenance_banner = self.maintenance_banner.strip()[:280]

	def on_update(self):
		if self.active_preset:
			import frappe

			frappe.db.set_value("Clinic UI Preset", self.active_preset, "is_active", 1)
		ui_config.invalidate(self.active_preset, None)
