# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

from clinic_hub.constants import ROLE_PORTAL


class ClinicFeedback(Document):
	def validate(self):
		appt = frappe.db.get_value(
			"Clinic Appointment", self.appointment, ["patient", "practitioner", "status"], as_dict=True
		)
		if not appt or appt.status != "Completed":
			frappe.throw(_("Feedback can only be given for completed appointments"))
		self.patient, self.practitioner = appt.patient, appt.practitioner
		roles = frappe.get_roles()
		if ROLE_PORTAL in roles and not set(roles) & {"Clinic Admin", "Receptionist", "System Manager"}:
			own = frappe.db.get_value("Clinic Patient", {"user": frappe.session.user}, "name")
			if own != appt.patient:
				raise frappe.PermissionError
		if self.rating is not None and not 0 <= float(self.rating) <= 1:
			frappe.throw(_("Rating must be between 0 and 1 (fraction of stars)"))
