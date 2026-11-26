# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, getdate, now_datetime, nowdate

from clinic_hub.exceptions import DuplicatePatientError
from clinic_hub.services import patient_sync
from clinic_hub.utils.masking import dedupe_key, mask_identifier, normalize_mobile


class ClinicPatient(Document):
	def validate(self):
		self.first_name = (self.first_name or "").strip()
		self.last_name = (self.last_name or "").strip() or None
		self.full_name = " ".join(p for p in (self.first_name, self.last_name) if p)
		if self.dob:
			if getdate(self.dob) > getdate(nowdate()):
				frappe.throw(_("Date of birth cannot be in the future"))
			days = date_diff(nowdate(), self.dob)
			self.age = f"{days // 365} y" if days >= 365 else f"{days // 30} m"
		if self.mobile:
			digits = normalize_mobile(self.mobile)
			if len(digits) < 8:
				frappe.throw(_("Enter a valid mobile number"))
		self.id_number_masked = mask_identifier(self.id_number) if self.id_number else self.id_number_masked
		if not self.id_number:
			self.id_number_masked = None
		self._consent_timestamp()
		self._dedupe()

	def _consent_timestamp(self):
		fields = ("consent_data_use", "consent_sms", "consent_whatsapp", "consent_email")
		before = self.get_doc_before_save()
		if self.is_new() or (before and any(before.get(f) != self.get(f) for f in fields)):
			self.consent_recorded_on = now_datetime()

	def _dedupe(self):
		rule = (
			frappe.db.get_single_value("Clinic Settings", "patient_dedupe_rule") or "Mobile + Date of Birth"
		)
		key = dedupe_key(rule, self.mobile, str(self.dob) if self.dob else None)
		self.dedupe_key = key
		if key:
			other = frappe.db.get_value(
				"Clinic Patient", {"dedupe_key": key, "name": ("!=", self.name)}, "name"
			)
			if other:
				frappe.throw(
					_("A patient with the same mobile number and date of birth already exists: {0}").format(
						other
					),
					DuplicatePatientError,
				)

	def after_insert(self):
		patient_sync.ensure_customer(self)

	def on_update(self):
		if not self.flags.in_insert:
			patient_sync.sync_to_erpnext(self)
		if self.user:
			roles = frappe.get_roles(self.user)
			if "Clinic Portal User" not in roles:
				frappe.get_doc("User", self.user).add_roles("Clinic Portal User")

	def on_trash(self):
		patient_sync.block_delete_if_linked(self)
		frappe.flags.in_clinic_patient_delete = True

	def after_delete(self):
		patient_sync.after_patient_delete(self)
		frappe.flags.in_clinic_patient_delete = False

	def onload(self):
		self.set_onload("open_in_clinic_ui", f"/clinic/patients/{self.name}")
