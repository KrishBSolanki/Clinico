# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

from frappe.model.document import Document

from clinic_hub.services import ui_config


class ClinicUIFont(Document):
	def validate(self):
		ui_config.validate_font(self)

	def on_update(self):
		ui_config.invalidate(None, None)

	def on_trash(self):
		ui_config.invalidate(None, None)
