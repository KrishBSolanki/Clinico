"""Section 8 roles and permission-denied cases for every whitelisted API module."""

import frappe

from clinic_hub.services import appointments as svc
from clinic_hub.tests.integration.utils import (
	ClinicTestCase,
	book,
	make_patient,
	make_practitioner,
	make_user,
)


class TestRowLevelPermissions(ClinicTestCase):
	def setUp(self):
		super().setUp()
		self.doc_user = make_user("doc.perm@example.com", ["Doctor"])
		self.other_user = make_user("doc.other@example.com", ["Doctor"])
		self.mine = make_practitioner(user=self.doc_user)
		self.other = make_practitioner(user=self.other_user)
		self.p1, self.p2 = make_patient("Mine"), make_patient("Theirs")
		self.a1 = book(self.p1.name, self.mine.name)
		self.a2 = book(self.p2.name, self.other.name)

	def test_doctor_sees_only_own_appointments_and_patients(self):
		frappe.set_user(self.doc_user)
		names = frappe.get_list("Clinic Appointment", pluck="name")
		self.assertIn(self.a1.name, names)
		self.assertNotIn(self.a2.name, names)
		patients = frappe.get_list("Clinic Patient", pluck="name")
		self.assertIn(self.p1.name, patients)
		self.assertNotIn(self.p2.name, patients)
		self.assertFalse(frappe.has_permission("Clinic Appointment", "read", self.a2.name))

	def test_receptionist_cannot_read_encounters(self):
		svc.transition(self.a1.name, "Check In", ignore_permissions=True)
		from clinic_hub.services.encounters import create_from_appointment

		frappe.set_user(self.doc_user)
		enc = create_from_appointment(self.a1.name)
		frappe.set_user(make_user("rec.perm@example.com", ["Receptionist"]))
		self.assertFalse(frappe.has_permission("Clinic Encounter", "read", enc))

	def test_encounter_read_is_logged(self):
		svc.transition(self.a1.name, "Check In", ignore_permissions=True)
		from clinic_hub.api.encounters import get_encounter
		from clinic_hub.services.encounters import create_from_appointment

		frappe.set_user(self.doc_user)
		enc = create_from_appointment(self.a1.name)
		get_encounter(enc)
		frappe.set_user("Administrator")
		self.assertTrue(
			frappe.db.exists(
				"Clinic Access Log",
				{"user": self.doc_user, "reference_name": enc, "action": "Read Encounter"},
			)
		)

	def test_id_number_hidden_without_permlevel(self):
		p = make_patient("IdHidden", id_type="PAN", id_number="ABCDE1234F")
		book(p.name, self.mine.name, time="10:00:00")
		frappe.set_user(self.doc_user)
		from clinic_hub.api.patients import get_patient

		data = get_patient(p.name)
		self.assertFalse(data.get("id_number"))
		self.assertEqual(data["id_number_masked"], "XXXXXX234F")


class TestAPIPermissionDenied(ClinicTestCase):
	"""At least one denied case per API module."""

	def setUp(self):
		super().setUp()
		self.nobody = make_user(
			"nobody.api@example.com", ["Blogger"] if frappe.db.exists("Role", "Blogger") else []
		)
		self.patient = make_patient("ApiDenied")
		self.prac = make_practitioner()
		self.appt = book(self.patient.name, self.prac.name)

	def assertDenied(self, fn, *args, **kwargs):
		frappe.set_user(self.nobody)
		try:
			with self.assertRaises(frappe.PermissionError):
				fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_appointments(self):
		from clinic_hub.api import appointments

		self.assertDenied(
			appointments.book,
			patient=self.patient.name,
			practitioner=self.prac.name,
			appointment_date="2030-01-07",
			start_time="09:00",
		)
		self.assertDenied(appointments.get_appointment, self.appt.name)
		self.assertDenied(appointments.get_slots, self.prac.name, "2030-01-07")
		self.assertDenied(appointments.transition, self.appt.name, "Confirm")

	def test_patients(self):
		from clinic_hub.api import patients

		self.assertDenied(patients.get_patient, self.patient.name)
		self.assertDenied(patients.create_patient, {"first_name": "X"})
		self.assertDenied(patients.get_timeline, self.patient.name)

	def test_billing_encounters_pharmacy_lab_reports_ui(self):
		from clinic_hub.api import billing, encounters, lab, pharmacy, reports, settings, ui_config

		self.assertDenied(billing.create_invoice, self.appt.name)
		self.assertDenied(billing.list_invoices)
		self.assertDenied(encounters.start, self.appt.name)
		self.assertDenied(pharmacy.alerts)
		self.assertDenied(lab.collect_sample, "x")
		self.assertDenied(reports.dashboard_summary)
		self.assertDenied(ui_config.list_presets)
		self.assertDenied(settings.save_settings, {})

	def test_public_portal_requires_portal_role(self):
		from clinic_hub.api import public

		self.assertDenied(public.my_appointments)

	def test_public_booking_does_not_leak_existing_patient(self):
		from clinic_hub.api import public
		from clinic_hub.tests.integration.utils import next_weekday

		frappe.set_user("Guest")
		try:
			res = public.book(
				practitioner=self.prac.name,
				appointment_date=str(next_weekday(3)),
				start_time="09:00",
				first_name="Someone",
				mobile=self.patient.mobile,
				dob=str(self.patient.dob),
				consent=1,
			)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(set(res), {"reference", "date", "time", "practitioner"})
		self.assertEqual(
			frappe.db.get_value("Clinic Appointment", res["reference"], "patient"), self.patient.name
		)
