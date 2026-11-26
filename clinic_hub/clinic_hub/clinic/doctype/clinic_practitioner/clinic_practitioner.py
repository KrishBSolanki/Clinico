# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from clinic_hub.exceptions import LinkedRecordsError
from clinic_hub.services import practitioner_sync, schedule_cache


class ClinicPractitioner(Document):
	def validate(self):
		for field in ("consultation_fee", "follow_up_fee"):
			if flt(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative").format(self.meta.get_label(field)))
		if self.follow_up_validity_days is not None and self.follow_up_validity_days < 0:
			frappe.throw(_("Follow-up validity cannot be negative"))
		practitioner_sync.link_employee(self)
		for rule in self.payout_rules:
			if rule.payout_type == "Percentage" and not 0 <= flt(rule.value) <= 100:
				frappe.throw(_("Payout row {0}: percentage must be between 0 and 100").format(rule.idx))

	def after_insert(self):
		practitioner_sync.ensure_supplier(self)

	def on_update(self):
		if not self.flags.in_insert:
			practitioner_sync.ensure_supplier(self)
		practitioner_sync.sync_user_permission(self)
		schedule_cache.clear_practitioner(self.name)

	def on_trash(self):
		if frappe.db.exists("Clinic Appointment", {"practitioner": self.name}):
			frappe.throw(
				_("Practitioner has appointments. Deactivate instead of deleting."), LinkedRecordsError
			)
		frappe.db.delete("User Permission", {"allow": "Clinic Practitioner", "for_value": self.name})
		schedule_cache.clear_practitioner(self.name)
