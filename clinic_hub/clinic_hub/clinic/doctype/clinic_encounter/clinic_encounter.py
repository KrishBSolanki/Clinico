# Copyright (c) 2026, Clinic Hub Contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

from clinic_hub.constants import ROLE_ADMIN
from clinic_hub.services import encounters
from clinic_hub.services.timeline import log_access


class ClinicEncounter(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.status == "Completed" and not self.flags.ignore_completed_lock:
			if ROLE_ADMIN not in frappe.get_roles() and "System Manager" not in frappe.get_roles():
				frappe.throw(_("Completed consultations can only be edited by a Clinic Admin"))
		if self.prescription_template and (
			before is None or before.prescription_template != self.prescription_template
		):
			encounters.apply_prescription_template(self, self.prescription_template)
		if self.diagnosis_template and (
			before is None or before.diagnosis_template != self.diagnosis_template
		):
			encounters.apply_diagnosis_template(self, self.diagnosis_template)
		encounters.compute_vitals(self)
		primaries = [d for d in self.diagnoses if d.is_primary]
		if len(primaries) > 1:
			frappe.throw(_("Only one diagnosis can be primary"))
		if self.certificate_from and self.certificate_to and self.certificate_to < self.certificate_from:
			frappe.throw(_("Certificate end date is before its start date"))

	def onload(self):
		if not self.is_new():
			log_access(self.patient, "Read Encounter", self.doctype, self.name)
		self.set_onload("open_in_clinic_ui", f"/clinic/consult/{self.name}")
