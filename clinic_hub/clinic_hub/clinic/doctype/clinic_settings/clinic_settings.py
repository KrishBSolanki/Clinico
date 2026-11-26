# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

from clinic_hub.services import schedule_cache


class ClinicSettings(Document):
	def validate(self):
		for field in (
			"default_income_account",
			"default_receivable_account",
			"payout_expense_account",
			"payout_payable_account",
		):
			account = self.get(field)
			if account and self.default_company:
				company = frappe.db.get_value("Account", account, "company")
				if company and company != self.default_company:
					frappe.throw(
						_("{0} belongs to {1}, not {2}").format(account, company, self.default_company)
					)
		if self.cancellation_window_hours is not None and self.cancellation_window_hours < 0:
			frappe.throw(_("Cancellation window cannot be negative"))

	def on_update(self):
		schedule_cache.clear_all()
		frappe.cache.delete_keys("clinic_hub:ui_config")
