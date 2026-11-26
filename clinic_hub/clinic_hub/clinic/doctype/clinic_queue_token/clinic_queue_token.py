# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

from frappe.model.document import Document

from clinic_hub.services import realtime


class ClinicQueueToken(Document):
	def on_update(self):
		realtime.queue_changed(self.branch, self.token_date)
