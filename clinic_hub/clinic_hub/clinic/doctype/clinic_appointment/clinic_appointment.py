# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

from clinic_hub.services import appointments, booking, realtime
from clinic_hub.services import status_rules as sr


class ClinicAppointment(Document):
	def validate(self):
		if self.status not in ("Cancelled", "No Show"):
			if (
				not frappe.db.get_value("Clinic Patient", self.patient, "status") == "Active"
				and self.is_new()
			):
				frappe.throw(_("Patient {0} is disabled").format(self.patient))
		appointments.validate_status_change(self)
		appointments.apply_defaults(self)
		if self.package_usage and self.is_new():
			from clinic_hub.services.packages import validate_for_booking

			validate_for_booking(self.package_usage, self.service, self.patient)
		booking.assign_slot(self)

	def after_insert(self):
		from clinic_hub.services import notifications

		if self.mode == "Video" and not self.video_link:
			appointments.apply_defaults(self)
			if self.video_link:
				self.db_set("video_link", self.video_link, update_modified=False)
		notifications.notify("booking", self)
		realtime.appointment_changed(self, "created")

	def on_update(self):
		before = self.get_doc_before_save()
		if before and before.status != self.status:
			appointments.after_status_change(self, before.status)
		elif self.flags.rescheduled:
			appointments.after_reschedule(self)
		if not self.flags.in_insert:
			realtime.appointment_changed(self)

	def on_trash(self):
		if self.sales_invoice and frappe.db.get_value("Sales Invoice", self.sales_invoice, "docstatus") == 1:
			frappe.throw(_("Cannot delete an appointment with a submitted invoice. Cancel it instead."))
		if self.encounter:
			frappe.throw(_("Cannot delete an appointment with a consultation record"))
		from clinic_hub.services import calendar_sync

		calendar_sync.remove_event(self)
		if self.queue_token and frappe.db.exists("Clinic Queue Token", self.queue_token):
			frappe.delete_doc("Clinic Queue Token", self.queue_token, ignore_permissions=True, force=True)

	def onload(self):
		self.set_onload("allowed_actions", sr.allowed_actions(self.status, frappe.get_roles()))
		self.set_onload("open_in_clinic_ui", f"/clinic/appointments?open={self.name}")
